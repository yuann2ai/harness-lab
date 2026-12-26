import json

import pytest

from harness import examples, models
from harness.suite import INDEX


@pytest.mark.parametrize("key", list(INDEX))
def test_example_signature(key):
    task = INDEX[key]
    schema = examples.schema(task)
    assert set(schema["required"]) == set(task.names + ["expected", "reason"])
    assert not schema["additionalProperties"]


def test_status_code_probe_is_a_small_array(monkeypatch):
    def capture(method, path, payload, timeout):
        schema = payload["format"]["properties"]
        assert schema["codes"]["maxItems"] == 4 and schema["expected"]["maxItems"] == 4
        return {
            "message": {
                "content": json.dumps({"codes": [500, 501, 500], "expected": [500], "reason": "중복"})
            }
        }

    monkeypatch.setattr(models, "local", capture)
    reply = models.infer("reviewer", "design", "retryable", {})
    assert reply["warning"] is None
    assert json.loads(reply["data"]["args_json"]) == [[500, 501, 500]]
    assert json.loads(reply["data"]["expected_json"]) == [500]


def test_node_shapes():
    content = json.dumps(
        {
            "nodes": [{"name": "N", "online": False, "free_MB": 90}],
            "expected": None,
            "reason": "오프라인",
        }
    )
    probe = examples.unpack(INDEX["pick"], content)
    assert json.loads(probe["args_json"]) == [[["N", False, 90]]]
    assert json.loads(probe["expected_json"]) is None
