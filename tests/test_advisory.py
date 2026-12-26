import asyncio

import pytest

from harness import models
from harness.flow import Run, fixture_call
from harness.grade import grade
from harness.suite import INDEX


def test_missing_name_feedback():
    result = grade(INDEX["latency"], "sorted(nums)[0]", {})
    test = result["tests"][0]
    assert not test["passed"]
    assert test["error"] == "NameError"
    assert "nums" in test["diagnostic"] and "inputs ms" in test["diagnostic"]


def bad_model(*_args, **_kwargs):
    return {
        "message": {"content": '{"args_json":"[[100'},
        "done_reason": "length",
        "eval_count": 384,
        "prompt_eval_count": 215,
        "eval_duration": 123000000,
    }


@pytest.mark.parametrize("phase", ["design", "review"])
def test_advisory_failure_counted_without_changing_grade(monkeypatch, phase):
    monkeypatch.setattr(models, "local", bad_model)
    events = []

    async def emit(event):
        events.append(event)

    async def mock(role, action, key, context):
        if action == phase:
            return models.infer(role, action, key, context)
        return await fixture_call(role, action, key, context)

    asyncio.run(Run("test", "fixture", mock, emit).execute(["retryable"]))
    fact = next(
        e["span"]
        for e in events
        if e["type"] == "span" and e["span"]["phase"] == phase and e["span"]["status"] == "done"
    )
    assert fact["warning"] == "OutputLimit"
    assert fact["input"] == 215 and fact["output"] == 384
    case = next(e["row"] for e in events if e["type"] == "case")
    assert case["final"]["correct"] == 6
    if phase == "design":
        assert case["first"]["exploratory"] is None
    if phase == "review":
        assert case["review"]["verdict"] is None
    assert events[-1]["total_tokens"] == 599


def test_invalid_code_is_never_substituted(monkeypatch):
    monkeypatch.setattr(models, "local", bad_model)
    with pytest.raises(ValueError):
        models.infer("coder", "build", "batches", {})


def test_limits_are_fixed_and_user_inputs_cannot_pick_model(monkeypatch):
    requests = []

    def capture(method, endpoint, body, **kwargs):
        requests.append(body)
        return {"message": {"content": '{"expression":"rate"}'}}

    monkeypatch.setattr(models, "local", capture)
    models.infer("coder", "repair", "charge", {"model": "untrusted"})
    assert requests[0]["model"] == models.TAGS["coder"]
    assert requests[0]["options"]["num_ctx"] == 4096
    assert requests[0]["format"]["additionalProperties"] is False
