"""Verify repeated live runs with the same tasks, models, decoding and prompts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

from .verify import check_files, expect

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = [
    ROOT / "harness/web/evidence/report.json",
    ROOT / "docs/repeats/run-02.json",
    ROOT / "docs/repeats/run-03.json",
]


def conditions(run):
    inventory = sorted(
        (n["role"], n["model"], n["digest"], n.get("quant"), n.get("loaded")) for n in run["nodes"]
    )
    return run["keys"], run["suite"], run["prompts"], run["settings"], inventory


def summarize(runs):
    """Describe repeatability. Repeated tasks do not increase the size of the test set."""
    expect(len(runs) >= 2, "need at least two runs")
    expect(len({r["id"] for r in runs}) == len(runs), "duplicate run")
    ref = runs[0]
    for r in runs:
        expect(r["mode"] == "live" and r["status"] == "done", "complete live runs only")
        expect(conditions(r) == conditions(ref), "incompatible conditions")
    throughput = {}
    for role in ref["models"]:
        spans = [s for r in runs for s in r["spans"] if s["agent"] == role]
        valid = [s for s in spans if s.get("inference_ms", 0) > 0]
        elapsed = sum(s["inference_ms"] for s in valid)
        throughput[role] = {
            "measured_calls": len(valid),
            "calls": len(spans),
            "output_tokens_per_second": round(1000 * sum(s["output"] for s in valid) / elapsed, 2)
            if elapsed
            else None,
        }
    rows = []
    for r in runs:
        m = r["metrics"]
        reviewed = [c for c in r["cases"] if c["review"]["verdict"] is not None]
        rows.append(
            {
                "id": r["id"],
                "elapsed_ms": r["duration_ms"],
                "total_tokens": r["total_tokens"],
                "initial_tasks": m["initial"]["passed"],
                "final_tasks": m["final"]["passed"],
                "initial_checks": m["initial"]["tests_passed"],
                "final_checks": m["final"]["tests_passed"],
                "gain_pp": m["gain_pp"],
                "repairs": m["retries"],
                "recovered": m["recovered"],
                "unchanged_repairs": sum(
                    c["repaired"] and c["first"]["expression"] == c["final"]["expression"]
                    for c in r["cases"]
                ),
                "reviews": len(reviewed),
                "review_agreements": sum(
                    c["first"]["passed"] == c["review"]["verdict"] for c in reviewed
                ),
                "approved_but_failed": sum(
                    c["review"]["verdict"] and not c["first"]["passed"] for c in reviewed
                ),
                "traces": len(r["spans"]),
                "warnings": sum(bool(s.get("warning")) for s in r["spans"]),
            }
        )
    stable = {}
    for idx, key in enumerate(ref["keys"]):
        pairs = {
            (r["cases"][idx]["first"]["expression"], r["cases"][idx]["final"]["expression"])
            for r in runs
        }
        stable[key] = len(pairs) == 1
    return {
        "runs": rows,
        "tasks": len(ref["keys"]),
        "tests": ref["metrics"]["final"]["tests"],
        "median_elapsed_ms": median(r["duration_ms"] for r in runs),
        "same_expression_pairs": sum(stable.values()),
        "variable_tasks": [k for k, v in stable.items() if not v],
        "throughput": throughput,
    }


def study(files):
    runs = []
    for path in files:
        check_files(path)
        runs.append(json.loads(path.read_text(encoding="utf8")))
    return summarize(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="*", default=REFERENCE)
    print(json.dumps(study(parser.parse_args().reports), indent=2, ensure_ascii=False))
