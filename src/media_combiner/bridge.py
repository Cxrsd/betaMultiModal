from __future__ import annotations

import argparse
import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np

from songscribe.capture import select_loopback, write_capture


class CaptureManager:
    def __init__(self, *, output_dir: Path, sample_rate: int = 48000) -> None:
        self.output_dir = output_dir
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._chunks: list[np.ndarray] = []
        self._speaker_query: str | None = None
        self._trim = False
        self._output: Path | None = None
        self._error: str | None = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "recording": self._thread is not None and self._thread.is_alive(),
                "output": str(self._output.resolve()) if self._output else None,
                "error": self._error,
            }

    def devices(self) -> dict[str, Any]:
        import soundcard as sc

        default = sc.default_speaker()
        return {
            "default": default.name,
            "speakers": [speaker.name for speaker in sc.all_speakers()],
        }

    def probe(
        self,
        *,
        seconds: float = 8.0,
        speaker_query: str | None = None,
        trim: bool = False,
    ) -> dict[str, Any]:
        if seconds <= 0:
            raise ValueError("seconds must be positive")
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("recording is already running")

        speaker, loopback = select_loopback(speaker_query)
        frame_count = round(seconds * self.sample_rate)
        with loopback.recorder(samplerate=self.sample_rate, channels=2) as recorder:
            samples = recorder.record(numframes=frame_count)

        output = self.output_dir / f"probe-{timestamp_slug()}.flac"
        captured, written = write_capture(
            output,
            samples,
            self.sample_rate,
            threshold_db=-45.0,
            trim=trim,
        )
        return {
            "recording": False,
            "speaker": speaker.name,
            "path": str(output.resolve()),
            "captured_seconds": captured,
            "saved_seconds": written,
        }

    def start(
        self,
        *,
        speaker_query: str | None = None,
        trim: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("recording is already running")
            self._stop_event.clear()
            self._chunks = []
            self._speaker_query = speaker_query
            self._trim = trim
            self._output = self.output_dir / f"capture-{timestamp_slug()}.flac"
            self._error = None
            self._thread = threading.Thread(target=self._record_loop, daemon=True)
            self._thread.start()
            return {"recording": True, "path": str(self._output.resolve())}

    def stop(self) -> dict[str, Any]:
        with self._lock:
            thread = self._thread
            output = self._output
        if thread is None:
            return {"recording": False, "path": None}

        self._stop_event.set()
        thread.join(timeout=10)

        with self._lock:
            self._thread = None
            chunks = self._chunks
            error = self._error
            self._chunks = []

        if error:
            raise RuntimeError(error)
        if not chunks:
            raise RuntimeError("no audio was captured")
        if output is None:
            raise RuntimeError("output path was not prepared")

        samples = np.concatenate(chunks)
        captured, written = write_capture(
            output,
            samples,
            self.sample_rate,
            threshold_db=-45.0,
            trim=self._trim,
        )
        return {
            "recording": False,
            "path": str(output.resolve()),
            "captured_seconds": captured,
            "saved_seconds": written,
        }

    def _record_loop(self) -> None:
        try:
            speaker, loopback = select_loopback(self._speaker_query)
            del speaker
            frames = round(0.25 * self.sample_rate)
            with loopback.recorder(samplerate=self.sample_rate, channels=2) as recorder:
                while not self._stop_event.is_set():
                    chunk = recorder.record(numframes=frames)
                    with self._lock:
                        self._chunks.append(chunk)
        except Exception as error:  # noqa: BLE001 - report across thread boundary
            with self._lock:
                self._error = str(error)


class BridgeHandler(BaseHTTPRequestHandler):
    manager: CaptureManager

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self) -> None:
        try:
            if self.path == "/health":
                self._send_json({"ok": True, **self.manager.status()})
            elif self.path == "/audio/devices":
                self._send_json({"ok": True, **self.manager.devices()})
            elif self.path == "/audio/status":
                self._send_json({"ok": True, **self.manager.status()})
            else:
                self._send_json({"ok": False, "error": "not found"}, status=404)
        except Exception as error:  # noqa: BLE001 - HTTP boundary
            self._send_json({"ok": False, "error": str(error)}, status=500)

    def do_POST(self) -> None:
        try:
            payload = self._read_json()
            if self.path == "/audio/probe":
                result = self.manager.probe(
                    seconds=float(payload.get("seconds", 8.0)),
                    speaker_query=payload.get("speaker"),
                    trim=bool(payload.get("trim", False)),
                )
                self._send_json({"ok": True, **result})
            elif self.path == "/audio/start":
                result = self.manager.start(
                    speaker_query=payload.get("speaker"),
                    trim=bool(payload.get("trim", False)),
                )
                self._send_json({"ok": True, **result})
            elif self.path == "/audio/stop":
                result = self.manager.stop()
                self._send_json({"ok": True, **result})
            else:
                self._send_json({"ok": False, "error": "not found"}, status=404)
        except Exception as error:  # noqa: BLE001 - HTTP boundary
            self._send_json({"ok": False, "error": str(error)}, status=500)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[bridge] {self.address_string()} - {format % args}")

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _send_json(self, payload: dict[str, Any], *, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")


def timestamp_slug() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media-combiner-bridge",
        description="Local bridge for browser extension actions that need Python.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output-dir", type=Path, default=Path("captures"))
    parser.add_argument("--rate", type=int, default=48000)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    BridgeHandler.manager = CaptureManager(
        output_dir=args.output_dir.resolve(),
        sample_rate=args.rate,
    )
    server = ThreadingHTTPServer((args.host, args.port), BridgeHandler)
    print(f"Media Combiner bridge listening on http://{args.host}:{args.port}")
    print(f"Output directory: {args.output_dir.resolve()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping bridge...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
