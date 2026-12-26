"""Paired A/B metrics. Missing model calls never become failed test cases."""

from statistics import median


def total_tokens(span):
    return span.get("input", 0) + span.get("output", 0)


def metrics(rows):
    n = len(rows)
    if not n:
        return None

    def side(which):
        passed = sum(r[which]["passed"] for r in rows)
        return {
            "passed": passed,
            "tasks": n,
            "pass_pct": round(100 * passed / n, 2),
            "tests_passed": sum(r[which]["correct"] for r in rows),
            "tests": sum(r[which]["total"] for r in rows),
            "median_ms": round(median(r[which]["wall_ms"] for r in rows)),
            "tokens": sum(r[which]["tokens"] for r in rows),
            "avg_tokens": round(sum(r[which]["tokens"] for r in rows) / n, 1),
        }

    a, b = side("first"), side("final")
    recovered = b["passed"] - a["passed"]
    return {
        "initial": a,
        "final": b,
        "gain_pp": round(100 * recovered / n, 2),
        "recovered": recovered,
        "retries": sum(r["repaired"] for r in rows),
        "extra_tokens": b["tokens"] - a["tokens"],
    }
