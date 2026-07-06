from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from faster_whisper import WhisperModel


@dataclass(frozen=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    confidence: float


def load_model(model_name: str, device: str, compute_type: str) -> WhisperModel:
    try:
        return WhisperModel(model_name, device=device, compute_type=compute_type)
    except Exception:
        if device != "cuda":
            raise
        return WhisperModel(model_name, device="cpu", compute_type="int8")


def transcribe_regions(
    model: WhisperModel,
    regions: Iterable[tuple[Path, float]],
    *,
    language: str | None,
    initial_prompt: str | None,
) -> list[TranscriptSegment]:
    output: list[TranscriptSegment] = []
    for audio_path, offset in regions:
        segments, _ = model.transcribe(
            str(audio_path),
            language=language,
            task="transcribe",
            beam_size=5,
            temperature=0.0,
            condition_on_previous_text=False,
            initial_prompt=initial_prompt,
            word_timestamps=True,
            vad_filter=False,
        )
        for segment in segments:
            text = segment.text.strip()
            if not text:
                continue
            probabilities = [
                word.probability
                for word in (segment.words or [])
                if word.probability is not None
            ]
            confidence = (
                sum(probabilities) / len(probabilities) if probabilities else 0.0
            )
            output.append(
                TranscriptSegment(
                    start=offset + segment.start,
                    end=offset + segment.end,
                    text=text,
                    confidence=confidence,
                )
            )
    return output


def segment_to_dict(segment: TranscriptSegment) -> dict[str, object]:
    return asdict(segment)
