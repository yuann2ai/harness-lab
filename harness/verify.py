"""Replay recorded answers locally. No network or model credentials required."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .grade import grade
from .metrics import metrics, total_tokens
from .models import ACTIONS, TAGS
from .reports import report_files
from .suite import VERSION, selected


def expect(test, msg):
    if not test:
        raise ValueError(msg)


def verify(run):
    expect(run["version"] == 1 and run["suite"] == VERSION, "unknown test suite")
    expect(run["status"] == "done", "only completed evaluations can be verified")
    expect(run["mode"] in {"live", "fixture"}, "mode")
    tasks = selected(run["keys"])
    live = run["mode"] == "live"
    if live:
        expect(run["models"] == TAGS, "model tags")
        expect(
            {node["role"] for node in run["nodes"] if node["ready"] and node.get("digest")} == set(TAGS),
            "model inventory",
        )
    spans = run["spans"]
    lookup = {s["id"]: s for s in spans}
    expect(len(spans) == len(lookup), "duplicate spans")
    for s in spans:
        phase = s["phase"]
        role = ACTIONS.get(phase, "eval")
        expect(s["trace_id"] == run["id"] and s["task"] in run["keys"], "unrelated trace")
        expect(s["status"] == "done" and s["agent"] == role, "incomplete or mismatched span")
        expect(
            s["model"] == ("fixed-tests" if role == "eval" else TAGS[role] if live else "fixture"),
            "model",
        )
        expect(
            all(
                isinstance(s[k], int) and s[k] >= 0
                for k in ("input", "output", "start_ms", "duration_ms")
            ),
            "negative time/count",
        )
        expect(s["start_ms"] + s["duration_ms"] <= run["duration_ms"], "outside total time")
        expect(
            all(
                p in lookup and lookup[p]["start_ms"] + lookup[p]["duration_ms"] <= s["start_ms"]
                for p in s["parents"]
            ),
            "invalid edge",
        )

    endpoints = []
    for task, row in zip(tasks, run["cases"], strict=True):
        key = task.key
        expect(all(row[k] == v for k, v in task.info().items()), f"{key} task changed")
        group = [s for s in spans if s["task"] == key and s["phase"] != "summary"]
        phases = {s["phase"]: s for s in group}
        edges = {
            "plan": [],
            "build": ["plan"],
            "design": ["plan"],
            "review": ["build", "design"],
            "grade": ["review"],
        }
        if row["repaired"]:
            edges.update(repair=["grade"], recheck=["repair"])
        expect(len(group) == len(edges) and phases.keys() == edges.keys(), f"{key} wrong stages")
        for name, preds in edges.items():
            expect(phases[name]["parents"] == [phases[n]["id"] for n in preds], f"{key} invalid parents")
        expect(row["repaired"] is (not row["first"]["passed"]), f"{key} retry rule")
        if not row["repaired"]:
            expect(row["first"] == row["final"], f"{key} unexplained change")
        for side, phase in (("first", "grade"), ("final", "recheck" if row["repaired"] else "grade")):
            answer = row[side]
            result = grade(task, answer["expression"], row["design"])
            expect(
                all(answer[k] == v for k, v in result.items()),
                f"{key} {side} cannot reproduce fixed/advisory tests",
            )
            stop = phases[phase]
            expect(
                stop["correct"] == result["correct"]
                and stop["passed"] == result["passed"]
                and stop["tests"] == result["total"],
                f"{key} evaluator span",
            )
            expect(
                stop["start_ms"] + stop["duration_ms"] - phases["plan"]["start_ms"] == answer["wall_ms"],
                f"{key} wall time",
            )
            counted = (
                group
                if side == "final"
                else [s for s in group if s["phase"] not in ("repair", "recheck")]
            )
            expect(sum(total_tokens(s) for s in counted) == answer["tokens"], f"{key} token total")
        endpoints.append(phases["recheck" if row["repaired"] else "grade"]["id"])
    final = [s for s in spans if s["phase"] == "summary"]
    expect(len(final) == 1 and final[0]["parents"] == endpoints, "incorrect summary edges")
    expect(metrics(run["cases"]) == run["metrics"], "metric mismatch")
    expect(sum(total_tokens(s) for s in spans) == run["total_tokens"], "token count mismatch")
    return run["metrics"]


def check_files(report):
    data = json.loads(report.read_text(encoding="utf-8"))
    stats = verify(data)
    for name, text in report_files(data).items():
        if name == "report.json":
            continue
        peer = report.with_name(name)
        if peer.exists():
            expect(peer.read_text(encoding="utf-8-sig") == text, f"mismatch in {name}")
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "report",
        nargs="?",
        type=Path,
        default=Path(__file__).parent / "web" / "evidence" / "report.json",
    )
    print(json.dumps(check_files(parser.parse_args().report), indent=2))
