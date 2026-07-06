from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .downloader import download_url
from .scanner import read_html_source, scan_html


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media-combiner",
        description="Find, capture, normalize, and process media from local/browser sources.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    scan = subcommands.add_parser("scan-html", help="Extract media URLs from HTML.")
    scan.add_argument("source", help="HTML file path or URL.")
    scan.add_argument("--base-url", help="Base URL for relative links.")
    scan.add_argument("--json", action="store_true", help="Print JSON instead of a table.")
    scan.add_argument("-o", "--output", type=Path, help="Write candidates to JSON.")

    download = subcommands.add_parser("download", help="Download one media URL.")
    download.add_argument("url")
    download.add_argument("-o", "--output", type=Path, default=Path("raw"))
    download.add_argument("--referer")

    capture = subcommands.add_parser(
        "capture-audio",
        help="Record system output audio. Same engine as songscribe-capture.",
    )
    capture.add_argument("output", nargs="?", type=Path, default=Path("capture.flac"))
    capture.add_argument("--seconds", type=float)
    capture.add_argument("--rate", type=int, default=48000)
    capture.add_argument("--speaker")
    capture.add_argument("--threshold-db", type=float, default=-45.0)
    capture.add_argument("--no-trim", action="store_true")
    capture.add_argument("--list-devices", action="store_true")

    scribe = subcommands.add_parser("scribe", help="Run the song transcription pipeline.")
    scribe.add_argument("args", nargs=argparse.REMAINDER)

    bridge = subcommands.add_parser("bridge", help="Run the local extension bridge.")
    bridge.add_argument("--host", default="127.0.0.1")
    bridge.add_argument("--port", type=int, default=8765)
    bridge.add_argument("--output-dir", type=Path, default=Path("captures"))
    bridge.add_argument("--rate", type=int, default=48000)

    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "scan-html":
        html_text, detected_base = read_html_source(args.source)
        candidates = scan_html(html_text, base_url=args.base_url or detected_base)
        payload = [candidate.to_dict() for candidate in candidates]
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print_candidates(candidates)
        return

    if args.command == "download":
        record = download_url(args.url, args.output, referer=args.referer)
        print(json.dumps(record.__dict__, ensure_ascii=False, indent=2))
        return

    if args.command == "capture-audio":
        from songscribe.capture import build_parser as build_capture_parser
        from songscribe.capture import main as capture_main

        capture_args = ["songscribe-capture"]
        if args.output:
            capture_args.append(str(args.output))
        if args.seconds is not None:
            capture_args.extend(["--seconds", str(args.seconds)])
        capture_args.extend(["--rate", str(args.rate)])
        if args.speaker:
            capture_args.extend(["--speaker", args.speaker])
        capture_args.extend(["--threshold-db", str(args.threshold_db)])
        if args.no_trim:
            capture_args.append("--no-trim")
        if args.list_devices:
            capture_args.append("--list-devices")

        del build_capture_parser
        previous = sys.argv
        try:
            sys.argv = capture_args
            capture_main()
        finally:
            sys.argv = previous
        return

    if args.command == "scribe":
        from songscribe.cli import main as scribe_main

        previous = sys.argv
        try:
            sys.argv = ["songscribe", *args.args]
            scribe_main()
        finally:
            sys.argv = previous
        return

    if args.command == "bridge":
        from .bridge import main as bridge_main

        previous = sys.argv
        try:
            sys.argv = [
                "media-combiner-bridge",
                "--host",
                args.host,
                "--port",
                str(args.port),
                "--output-dir",
                str(args.output_dir),
                "--rate",
                str(args.rate),
            ]
            bridge_main()
        finally:
            sys.argv = previous
        return


def print_candidates(candidates) -> None:
    for index, candidate in enumerate(candidates, start=1):
        print(f"{index:03d}  {candidate.kind:8}  {candidate.url}")


if __name__ == "__main__":
    main()
