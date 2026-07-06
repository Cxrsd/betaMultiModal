import numpy as np
import soundfile as sf

from songscribe.audio import find_active_regions


def test_find_active_regions_bridges_short_gap(tmp_path):
    sample_rate = 1000
    quiet = np.zeros(sample_rate, dtype=np.float32)
    loud = np.full(sample_rate, 0.1, dtype=np.float32)
    short_gap = np.zeros(500, dtype=np.float32)
    samples = np.concatenate([quiet, loud, short_gap, loud, quiet])
    path = tmp_path / "vocals.wav"
    sf.write(path, samples, sample_rate)

    regions = find_active_regions(
        path,
        frame_seconds=0.25,
        threshold_db=-30,
        bridge_seconds=0.5,
        padding_seconds=0,
    )

    assert regions == [(1.0, 3.5)]
