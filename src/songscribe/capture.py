from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import soundfile as sf


def find_content_bounds(
    samples: np.ndarray,
    sample_rate: int,
    *,
    threshold_db: float = -45.0,
    frame_seconds: float = 0.1,
    padding_seconds: float = 0.25,
) -> tuple[int, int]:
    """Return sample bounds containing non-silent audio."""
    if samples.ndim == 2:
        mono = samples.mean(axis=1)
    else:
        mono = samples
    if len(mono) == 0:
        return 0, 0

    frame_size = max(1, round(frame_seconds * sample_rate))
    frame_count = int(np.ceil(len(mono) / frame_size))
    padded = np.pad(mono, (0, frame_count * frame_size - len(mono)))
    frames = padded.reshape(frame_count, frame_size)
    rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-12)
    active = 20.0 * np.log10(rms + 1e-12) >= threshold_db
    indices = np.flatnonzero(active)
    if not len(indices):
        return 0, 0

    padding = round(padding_seconds * sample_rate)
    start = max(0, indices[0] * frame_size - padding)
    end = min(len(mono), (indices[-1] + 1) * frame_size + padding)
    return start, end


def select_loopback(speaker_query: str | None):
    try:
        import soundcard as sc
    except ImportError as error:
        raise RuntimeError(
            'System capture requires: pip install -e ".[capture]"'
        ) from error

    speakers = sc.all_speakers()
    if speaker_query:
        matches = [
            speaker
            for speaker in speakers
            if speaker_query.casefold() in speaker.name.casefold()
        ]
        if len(matches) != 1:
            names = "\n".join(f"  - {speaker.name}" for speaker in matches or speakers)
            raise RuntimeError(
                f'Speaker query "{speaker_query}" matched {len(matches)} devices:\n'
                f"{names}"
            )
        speaker = matches[0]
    else:
        speaker = sc.default_speaker()
    return speaker, sc.get_microphone(speaker.name, include_loopback=True)


def record_loopback(
    *,
    sample_rate: int,
    seconds: float | None,
    speaker_query: str | None,
    chunk_seconds: float = 0.25,
) -> tuple[np.ndarray, str]:
    speaker, loopback = select_loopback(speaker_query)
    chunk_frames = max(1, round(chunk_seconds * sample_rate))
    max_frames = round(seconds * sample_rate) if seconds else None
    chunks: list[np.ndarray] = []
    captured_frames = 0

    print(f"Recording: {speaker.name}")
    if seconds:
        print(f"Maximum duration: {seconds:g} seconds")
    else:
        print("Press Ctrl+C after the track ends.")
    print("Start playback now...")

    try:
        with loopback.recorder(samplerate=sample_rate, channels=2) as recorder:
            while max_frames is None or captured_frames < max_frames:
                frames = chunk_frames
                if max_frames is not None:
                    frames = min(frames, max_frames - captured_frames)
                chunk = recorder.record(numframes=frames)
                chunks.append(chunk)
                captured_frames += len(chunk)
    except KeyboardInterrupt:
        print("\nStopping capture...")

    if not chunks:
        return np.empty((0, 2), dtype=np.float32), speaker.name
    return np.concatenate(chunks), speaker.name


def write_capture(
    output: Path,
    samples: np.ndarray,
    sample_rate: int,
    *,
    threshold_db: float,
    trim: bool,
) -> tuple[float, float]:
    original_duration = len(samples) / sample_rate
    if trim:
        start, end = find_content_bounds(
            samples, sample_rate, threshold_db=threshold_db
        )
        if end <= start:
            raise RuntimeError(
                "No audible signal was captured. Check the selected output device."
            )
        samples = samples[start:end]

    output.parent.mkdir(parents=True, exist_ok=True)
    suffix = output.suffix.casefold()
    if suffix == ".flac":
        subtype = "PCM_24"
    elif suffix == ".wav":
        subtype = "PCM_24"
    else:
        raise RuntimeError("Output must use the .wav or .flac extension.")
    sf.write(output, samples, sample_rate, subtype=subtype)
    return original_duration, len(samples) / sample_rate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="songscribe-capture",
        description="Record browser/player audio from the Windows system output.",
    )
    parser.add_argument(
        "output",
        nargs="?",
        type=Path,
        default=Path("capture.flac"),
    )
    parser.add_argument(
        "--seconds",
        type=float,
        help="Stop after this many seconds instead of waiting for Ctrl+C.",
    )
    parser.add_argument("--rate", type=int, default=48000)
    parser.add_argument(
        "--speaker",
        help="Part of the output device name; default is the Windows default device.",
    )
    parser.add_argument(
        "--threshold-db",
        type=float,
        default=-45.0,
        help="Silence threshold used for trimming (default: -45 dB).",
    )
    parser.add_argument(
        "--no-trim",
        action="store_true",
        help="Keep silence before and after playback.",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List output devices and exit.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.seconds is not None and args.seconds <= 0:
        raise SystemExit("--seconds must be positive")

    if args.list_devices:
        try:
            import soundcard as sc
        except ImportError:
            raise SystemExit('Install capture support: pip install -e ".[capture]"')
        default = sc.default_speaker()
        for speaker in sc.all_speakers():
            marker = "*" if speaker.name == default.name else " "
            print(f"{marker} {speaker.name}")
        return

    try:
        samples, _ = record_loopback(
            sample_rate=args.rate,
            seconds=args.seconds,
            speaker_query=args.speaker,
        )
        captured, written = write_capture(
            args.output.resolve(),
            samples,
            args.rate,
            threshold_db=args.threshold_db,
            trim=not args.no_trim,
        )
    except RuntimeError as error:
        raise SystemExit(str(error)) from error

    print(f"Captured: {captured:.2f} s")
    print(f"Saved: {written:.2f} s")
    print(f"File: {args.output.resolve()}")


if __name__ == "__main__":
    main()
