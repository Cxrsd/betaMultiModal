"""Compatibility runner for Demucs with recent Torchaudio releases.

Torchaudio 2.9+ delegates file I/O to TorchCodec, while Demucs 4 still assumes
the old built-in WAV backend. Songscribe already normalizes input to WAV, so
SoundFile is a smaller and more reliable bridge for both reading and writing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import soundfile as sf
import torch


def _load_track(track: Path, audio_channels: int, samplerate: int) -> torch.Tensor:
    from demucs.audio import convert_audio

    samples, source_rate = sf.read(track, always_2d=True, dtype="float32")
    waveform = torch.from_numpy(samples.T.copy())
    return convert_audio(waveform, source_rate, samplerate, audio_channels)


def _save_audio(
    waveform: torch.Tensor,
    path: str | Path,
    samplerate: int,
    bitrate: int = 320,
    clip: str = "rescale",
    bits_per_sample: int = 16,
    as_float: bool = False,
    preset: int = 2,
) -> None:
    del bitrate, preset
    from demucs.audio import prevent_clip

    output = prevent_clip(waveform, mode=clip)
    samples = output.detach().cpu().numpy().T
    subtype = "FLOAT" if as_float else {16: "PCM_16", 24: "PCM_24", 32: "PCM_32"}[
        bits_per_sample
    ]
    sf.write(path, samples, samplerate, subtype=subtype)


def main() -> None:
    import demucs.separate

    demucs.separate.load_track = _load_track
    demucs.separate.save_audio = _save_audio
    demucs.separate.main(sys.argv[1:])


if __name__ == "__main__":
    main()
