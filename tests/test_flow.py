import asyncio
import json
import zipfile
from io import BytesIO

import pytest

from harness.fixtures import EXPRESSIONS
from harness.flow import Run, fixture_call
from harness.grade import grade
from harness.interpreter import Expression, same
from harness.reports import Store, bundle, report_files
from harness.suite import INDEX, TASKS, selected
from harness.verify import verify


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.key)
def test_reference_answers(task):
    result = grade(task, EXPRESSIONS[task.key][1], {})
    assert result["passed"] and result["correct"] == len(task.cases)


@pytest.mark.parametrize(
    "source",
    [
        "open('missing')",
        "ids.__class__",
        "list(range(100000))",
        "[0]*999999",
        "not valid python",
        "sum(i for i in range(10**10))",
    ],
)
def test_expression_restrictions(source):
    result = grade(INDEX["dedupe"], source, {})
    assert not result["passed"]
    assert all("error" in c for c in result["tests"])


def test_number_checks():
    assert same(1, 1.0) and same([1, 2], [1.0, 2])
    assert not same(False, 0)
    assert not same([1], [True])
    assert not same(1.00003, 1)
    assert not same([], ())


def test_next_consumes_only_first_element():
    source = "next((10 // n for n in values), None)"
    for values, expected in [([2, 0], 5), ([], None)]:
        expr = Expression(source)
        assert expr.read(expr.tree, {"values": values}) == expected
    expr = Expression("next(iter(values), 0)")
    assert expr.read(expr.tree, {"values": []}) == 0
    expr = Expression("next(values, None)")
    with pytest.raises(TypeError):
        expr.read(expr.tree, {"values": [1]})


def test_advisory_does_not_count():
    score = grade(
        INDEX["charge"], EXPRESSIONS["charge"][1], {"args_json": "[0,2]", "expected_json": "100"}
    )
    assert score["passed"] and not score["exploratory"]["passed"]
    assert len(score["tests"]) == 6


@pytest.mark.parametrize("keys", [[], ["bad"], ["charge", "charge"]])
def test_selection(keys):
    with pytest.raises(ValueError):
        selected(keys)


def test_full_graph_and_exports(tmp_path):
    store = Store(tmp_path)
    keys = list(INDEX)
    rid = store.new("fixture", keys, [])

    async def record(evt):
        store.update(rid, evt)

    asyncio.run(Run(rid, "fixture", fixture_call, record).execute(keys))
    saved = Store(tmp_path).data[rid]
    assert saved["status"] == "done" and saved["total_tokens"] == 0
    assert verify(saved) == saved["metrics"]
    m = saved["metrics"]
    assert (m["initial"]["passed"], m["final"]["passed"], m["gain_pp"], m["retries"]) == (6, 10, 40, 4)
    assert m["final"]["tests"] == 61
    assert all(s["status"] == "done" for s in saved["spans"])
    assert len(saved["spans"]) == 5 * len(keys) + 2 * 4 + 1
    lookup = {s["id"]: s for s in saved["spans"]}
    for s in saved["spans"]:
        assert all(
            lookup[p]["start_ms"] + lookup[p]["duration_ms"] <= s["start_ms"] for p in s["parents"]
        )
        if s["phase"] == "review":
            assert {lookup[p]["phase"] for p in s["parents"]} == {"design", "build"}
    assert len(saved["spans"][-1]["parents"]) == 10
    files = report_files(saved)
    assert len(files["metrics.csv"].splitlines()) == 11
    assert [json.loads(x) for x in files["traces.jsonl"].splitlines()] == saved["spans"]
    with zipfile.ZipFile(BytesIO(bundle(saved))) as z:
        assert json.loads(z.read("report.json")) == saved
        assert z.read("cases/charge/final.py.txt").startswith(b"def charge")
        assert not any(n.endswith(".py") for n in z.namelist())
    saved["cases"][0]["final"]["tests"][0]["expected"] = "incorrect"
    with pytest.raises(ValueError, match="cannot reproduce"):
        verify(saved)


def test_bad_repair_remains_failed_and_stops():
    events = []

    async def emit(e):
        events.append(e)

    async def broken(role, phase, key, ctx):
        result = await fixture_call(role, phase, key, ctx)
        if phase == "repair":
            result["data"]["expression"] = "None"
        return result

    asyncio.run(Run("test", "fixture", broken, emit).execute(["pick"]))
    row = next(e["row"] for e in events if e["type"] == "case")
    assert row["repaired"] and not row["final"]["passed"]
    assert (
        len(
            [
                e
                for e in events
                if e["type"] == "span"
                and e["span"]["phase"] == "repair"
                and e["span"]["status"] == "done"
            ]
        )
        == 1
    )


def test_partial_is_never_success(tmp_path):
    st = Store(tmp_path)
    rid = st.new("live", ["pick"], [])
    with pytest.raises(RuntimeError):
        st.new("fixture", ["pick"], [])
    rec = Store(tmp_path).data[rid]
    assert rec["status"] == "error" and rec["metrics"] is None
