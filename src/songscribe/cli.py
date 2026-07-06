from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from .audio import convert_to_wav, export_region, find_active_regions
from .output import write_outputs
from .separation import separate_vocals
from .transcription import load_model, transcribe_regions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="songscribe",
        description="Extract a draft lyric transcript from a song.",
    )
    parser.add_argument("audio", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("output"))
    parser.add_argument("--language", help="ISO language code, e.g. ru, en, de")
    parser.add_argument("--prompt", help="Artist/title/rare words supplied to Whisper")
    parser.add_argument("--whisper-model", default="large-v3")
    parser.add_argument("--separator-model", default="htdemucs_ft")
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--compute-type", default="float16")
    parser.add_argument("--threshold-db", type=float, default=-38.0)
    parser.add_argument("--uncertain-below", type=float, default=0.55)
    parser.add_argument(
        "--vocals",
        type=Path,
        help="Use an existing vocal stem and skip source separation.",
    )
    parser.add_argument(
        "--whole-file",
        action="store_true",
        help="Skip vocal-activity segmentation.",
    )
    parser.add_argument("--keep-work", action="store_true")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    source = args.audio.resolve()
    if not source.is_file():
        raise SystemExit(f"Audio file not found: {source}")

    output_dir = args.output.resolve()
    work_dir = output_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    normalized = convert_to_wav(source, work_dir / "input.wav")

    if args.vocals:
        vocals = convert_to_wav(args.vocals.resolve(), work_dir / "vocals.wav")
    else:
        vocals = separate_vocals(
            normalized,
            work_dir / "separated",
            model=args.separator_model,
            device=args.device,
        )

    region_inputs: list[tuple[Path, float]] = []
    if args.whole_file:
        region_inputs.append((vocals, 0.0))
    else:
        regions = find_active_regions(vocals, threshold_db=args.threshold_db)
        if not regions:
            region_inputs.append((vocals, 0.0))
        for index, (start, end) in enumerate(regions):
            chunk = work_dir / "chunks" / f"{index:04d}.wav"
            export_region(vocals, chunk, start, end)
            region_inputs.append((chunk, start))

    model = load_model(args.whisper_model, args.device, args.compute_type)
    segments = transcribe_regions(
        model,
        region_inputs,
        language=args.language,
        initial_prompt=args.prompt,
    )
    write_outputs(
        output_dir,
        segments,
        uncertain_below=args.uncertain_below,
    )
    if not args.keep_work:
        shutil.rmtree(work_dir)

    print(f"Done: {output_dir / 'lyrics.txt'}")
    print(f"Review low-confidence lines: {output_dir / 'review.txt'}")


if __name__ == "__main__":
    main()
