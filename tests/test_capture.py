import numpy as np

from songscribe.capture import find_content_bounds


def test_find_content_bounds_trims_silence_and_keeps_padding():
    sample_rate = 1000
    samples = np.concatenate(
        [
            np.zeros((1000, 2), dtype=np.float32),
            np.full((2000, 2), 0.1, dtype=np.float32),
            np.zeros((1000, 2), dtype=np.float32),
        ]
    )

    start, end = find_content_bounds(
        samples,
        sample_rate,
        threshold_db=-30,
        frame_seconds=0.1,
        padding_seconds=0.2,
    )

    assert start == 800
    assert end == 3200


def test_find_content_bounds_handles_silence():
    samples = np.zeros((1000, 2), dtype=np.float32)

    assert find_content_bounds(samples, 1000) == (0, 0)
