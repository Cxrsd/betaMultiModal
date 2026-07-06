from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf


def convert_to_wav(source: Path, destination: Path) -> Path:
    """Decode arbitrary media to a stereo 44.1 kHz PCM WAV."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "pcm_s16le",
        str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Audio conversion failed:\n{result.stderr[-2000:]}")
    return destination


def duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def find_active_regions(
    path: Path,
    *,
    frame_seconds: float = 0.25,
    threshold_db: float = -38.0,
    min_active_seconds: float = 1.0,
    bridge_seconds: float = 1.0,
    padding_seconds: float = 0.5,
) -> list[tuple[float, float]]:
    """Find vocal-active regions using RMS on an already separated vocal stem."""
    samples, sample_rate = sf.read(path, always_2d=True, dtype="float32")
    mono = samples.mean(axis=1)
    frame_size = max(1, round(frame_seconds * sample_rate))
    frame_count = int(np.ceil(len(mono) / frame_size))
    padded = np.pad(mono, (0, frame_count * frame_size - len(mono)))
    frames = padded.reshape(frame_count, frame_size)
    rms = np.sqrt(np.mean(np.square(frames), axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-12)
    active = db >= threshold_db

    bridge_frames = max(0, round(bridge_seconds / frame_seconds))
    if bridge_frames:
        false_runs = _runs(~active)
        for start, end in false_runs:
            if start > 0 and end < len(active) and end - start <= bridge_frames:
                active[start:end] = True

    min_frames = max(1, round(min_active_seconds / frame_seconds))
    padding_frames = max(0, round(padding_seconds / frame_seconds))
    regions: list[tuple[float, float]] = []
    total_seconds = len(mono) / sample_rate
    for start, end in _runs(active):
        if end - start < min_frames:
            continue
        padded_start = max(0, start - padding_frames) * frame_seconds
        padded_end = min(frame_count, end + padding_frames) * frame_seconds
        if regions and padded_start <= regions[-1][1]:
            regions[-1] = (regions[-1][0], min(total_seconds, padded_end))
        else:
            regions.append((padded_start, min(total_seconds, padded_end)))
    return regions


def export_region(source: Path, destination: Path, start: float, end: float) -> None:
    samples, sample_rate = sf.read(source, always_2d=True, dtype="float32")
    first = max(0, round(start * sample_rate))
    last = min(len(samples), round(end * sample_rate))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sf.write(destination, samples[first:last], sample_rate, subtype="PCM_16")


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    if len(mask) == 0:
        return []
    edges = np.diff(np.pad(mask.astype(np.int8), (1, 1)))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return list(zip(starts.tolist(), ends.tolist()))
