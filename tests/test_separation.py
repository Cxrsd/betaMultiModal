from songscribe.separation import _available_device


def test_cpu_request_is_preserved():
    assert _available_device("cpu") == "cpu"
