"""The downloadable evidence should reproduce the claims in the project report."""

import json
from copy import deepcopy
from zipfile import ZipFile

import pytest

from harness.study import REFERENCE, study, summarize
from harness.verify import check_files


def records():
    return [json.loads(p.read_text(encoding="utf-8")) for p in REFERENCE]


def test_after_idle_is_verified_separately():
    path = REFERENCE[1].with_name("after-idle.json")
    assert check_files(path)["final"]["tests_passed"] == 45
    idle = json.loads(path.read_text(encoding="utf-8"))
    assert idle["duration_ms"] == 54_744
    assert not any(n["loaded"] for n in idle["nodes"])
    assert [s["load_ms"] for s in idle["spans"][:3]] == [3314, 7491, 4305]
    with pytest.raises(ValueError, match="conditions"):
        summarize([records()[0], idle])


def test_published_runs_replay_and_match_report():
    result = study(REFERENCE)
    assert (result["tasks"], result["tests"], result["same_expression_pairs"]) == (10, 61, 10)
    assert result["median_elapsed_ms"] == 42193
    assert [r["elapsed_ms"] for r in result["runs"]] == [42193, 41834, 42427]
    for row in result["runs"]:
        assert (row["initial_tasks"], row["final_tasks"]) == (5, 6)
        assert (row["initial_checks"], row["final_checks"]) == (37, 45)
        assert (row["review_agreements"], row["approved_but_failed"]) == (6, 4)
        assert (row["unchanged_repairs"], row["recovered"], row["repairs"]) == (2, 1, 5)
        assert (row["traces"], row["warnings"], row["total_tokens"]) == (61, 0, 14433)


def test_archive_matches_standalone_downloads():
    folder = REFERENCE[0].parent
    with ZipFile(folder / "bundle.zip") as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == 34
        for key in ["report.json", "metrics.csv", "traces.jsonl"]:
            assert archive.read(key) == (folder / key).read_bytes()
        for row in records()[0]["cases"]:
            prefix = f"cases/{row['key']}/"
            for phase in ("first", "final"):
                assert row[phase]["expression"] in archive.read(prefix + phase + ".py.txt").decode()
            assert json.loads(archive.read(prefix + "checks.json"))["fixed"] == row["final"]["tests"]


def test_incompatible_or_identical_runs_are_not_repeats():
    first, second, _ = records()
    with pytest.raises(ValueError, match="duplicate"):
        summarize([first, first])
    for bad in ("settings", "prompts", "nodes", "keys"):
        other = deepcopy(second)
        if bad == "nodes":
            other["nodes"][0]["digest"] = "different"
        elif bad == "keys":
            other["keys"].reverse()
        else:
            other[bad] = None
        with pytest.raises(ValueError, match="conditions"):
            summarize([first, other])
    second["mode"] = "fixture"
    with pytest.raises(ValueError, match="live"):
        summarize([first, second])


def test_variable_output_and_unmeasured_throughput_are_reported():
    first, second, _ = records()
    second["cases"][0]["final"]["expression"] = "None"
    for r in [first, second]:
        for span in r["spans"]:
            if span["agent"] == "lead":
                span.pop("inference_ms", None)
    result = summarize([first, second])
    assert result["variable_tasks"] == ["pick"]
    assert result["throughput"]["lead"]["output_tokens_per_second"] is None
