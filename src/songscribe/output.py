from __future__ import annotations

import json
from pathlib import Path

from .transcription import TranscriptSegment, segment_to_dict


def write_outputs(
    output_dir: Path,
    segments: list[TranscriptSegment],
    *,
    uncertain_below: float,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    text_lines = []
    review_lines = []
    for segment in segments:
        text_lines.append(segment.text)
        if segment.confidence < uncertain_below:
            review_lines.append(
                f"[{format_clock(segment.start)}] "
                f"({segment.confidence:.0%}) {segment.text}"
            )

    (output_dir / "lyrics.txt").write_text(
        "\n".join(text_lines) + "\n", encoding="utf-8"
    )
    (output_dir / "review.txt").write_text(
        "\n".join(review_lines) + ("\n" if review_lines else ""), encoding="utf-8"
    )
    (output_dir / "transcript.json").write_text(
        json.dumps(
            [segment_to_dict(segment) for segment in segments],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (output_dir / "lyrics.srt").write_text(
        _to_srt(segments), encoding="utf-8"
    )


def format_clock(seconds: float) -> str:
    whole = max(0, int(seconds))
    return f"{whole // 60:02d}:{whole % 60:02d}"


def _srt_timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _to_srt(segments: list[TranscriptSegment]) -> str:
    blocks = []
    for index, segment in enumerate(segments, start=1):
        blocks.append(
            f"{index}\n"
            f"{_srt_timestamp(segment.start)} --> {_srt_timestamp(segment.end)}\n"
            f"{segment.text}\n"
        )
    return "\n".join(blocks)
