import pytest

from harness.probe import decode, frame, probe


def test_frames_are_data_only():
    value = {"field": "한글과 따옴표 '", "cases": [False, None]}
    text = frame(value)
    assert text.isalnum()
    assert value == decode(text)
    with pytest.raises(ValueError):
        decode("ff" * 20000)


def test_role_validation():
    with pytest.raises(ValueError):
        probe("reviewer", {"phase": "build", "key": "pick", "context": {}})
