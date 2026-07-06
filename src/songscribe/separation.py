from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _available_device(requested: str) -> str:
    if requested != "cuda":
        return requested
    try:
        import torch
    except ImportError:
        return "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"


def separate_vocals(
    source_wav: Path,
    output_root: Path,
    *,
    model: str = "htdemucs_ft",
    device: str = "cuda",
) -> Path:
    selected_device = _available_device(device)
    command = [
        sys.executable,
        "-m",
        "songscribe.demucs_runner",
        "--two-stems",
        "vocals",
        "--float32",
        "-n",
        model,
        "-d",
        selected_device,
        "-o",
        str(output_root),
        str(source_wav),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            "Vocal separation failed.\n"
            f"{result.stderr[-4000:]}"
        )

    vocals = output_root / model / source_wav.stem / "vocals.wav"
    if not vocals.exists():
        raise RuntimeError(f"Demucs completed but did not create {vocals}")
    return vocals
