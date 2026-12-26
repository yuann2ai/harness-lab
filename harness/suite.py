"""Fixed, public task definitions. Models see the specification, never the reference solution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

VERSION = "cluster-utils-1"


@dataclass(frozen=True)
class Task:
    key: str
    title: str
    params: str
    spec: str
    cases: list[tuple[list[Any], Any]]

    @property
    def signature(self):
        return f"{self.key}({self.params})"

    @property
    def names(self):
        return self.params.split(", ")

    def info(self):
        return {
            "key": self.key,
            "title": self.title,
            "signature": self.signature,
            "spec": self.spec,
            "tests": len(self.cases),
        }


TASKS = [
    Task(
        "pick",
        "온라인 GPU 선택",
        "nodes",
        "Each node is [name, online_bool, free_MB]. Return the name of the online node with most free_MB. "
        "Break ties by lexicographically smallest name. Return None if none online.",
        [
            ([[["A", False, 10000], ["B", True, 6000]]], "B"),
            ([[["Z", True, 5], ["A", True, 5], ["M", False, 10]]], "A"),
            ([[]], None),
            ([[["A", False, 2]]], None),
            ([[["C", True, 0]]], "C"),
            ([[["C", True, 6], ["B", True, 8], ["A", True, 5]]], "B"),
        ],
    ),
    Task(
        "latency",
        "중앙 지연 시간",
        "ms",
        "Return the median of unsorted nonnegative numbers. For even size average the middle two. "
        "Return None for empty input.",
        [
            ([[90, 5, 8, 1]], 6.5),
            ([[11, 7, 2]], 7),
            ([[]], None),
            ([[4]], 4),
            ([[0, 0, 100, 100]], 50),
            ([[6, 0, 2, 2, 9]], 2),
        ],
    ),
    Task(
        "dedupe",
        "실행 ID 중복 제거",
        "ids",
        "Given a list of case-sensitive strings, remove duplicates preserving first occurrence order. "
        "Keep the empty string if present. Return a list.",
        [
            ([["z", "a", "z", "B"]], ["z", "a", "B"]),
            ([[]], []),
            ([["A", "a", "A"]], ["A", "a"]),
            ([["", "b", "", "a"]], ["", "b", "a"]),
            ([["x", "x", "x"]], ["x"]),
            ([["t"]], ["t"]),
        ],
    ),
    Task(
        "clip",
        "동시 요청 수 제한",
        "counts, lo, hi",
        "Clamp each integer in counts to the inclusive range [lo, hi], preserving order. lo <= hi. Return a list.",
        [
            ([[1, 9, -1, 3], 1, 5], [1, 5, 1, 3]),
            ([[], 1, 3], []),
            ([[1, 2, 7], 4, 4], [4, 4, 4]),
            ([[-8, -1, 0], -5, -2], [-5, -2, -2]),
            ([[3, 6, 6], 0, 8], [3, 6, 6]),
            ([[21], 0, 0], [0]),
        ],
    ),
    Task(
        "streak",
        "최장 장애 구간",
        "flags",
        "flags contains only the integers 0 and 1. Return the longest run of consecutive ones, or 0 if none.",
        [
            ([[1, 1, 0, 1, 1, 1, 0, 1]], 3),
            ([[]], 0),
            ([[0, 0, 0]], 0),
            ([[1, 1, 1]], 3),
            ([[1, 0, 1, 0, 1]], 1),
            ([[0, 0, 1, 1, 1, 1]], 4),
        ],
    ),
    Task(
        "p95",
        "95백분위 응답 시간",
        "samples",
        "Return nearest-rank P95 for unsorted integer samples. Sort ascending, then take rank "
        "ceil(95*n/100) starting at rank 1. Return None if empty.",
        [
            ([[]], None),
            ([[4, 2, 7, 5]], 7),
            ([list(range(20, 0, -1))], 19),
            ([list(range(21))], 19),
            ([[1]], 1),
            ([list(range(1, 41))], 38),
        ],
    ),
    Task(
        "charge",
        "토큰 사용량 과금",
        "tokens, rate",
        "Nonnegative integer tokens are charged per started block of 1000 tokens at integer rate. "
        "Return the integer charge. Zero tokens cost zero.",
        [([0, 8], 0), ([1, 4], 4), ([1000, 3], 3), ([1001, 5], 10), ([9999, 2], 20), ([1500, 0], 0)],
    ),
    Task(
        "retryable",
        "재시도 대상 분류",
        "codes",
        "Return sorted distinct HTTP status integers eligible for retry. Include 408, 429, and "
        "500 through 599 inclusive except 501 and 505. Return a list.",
        [
            ([[503, 503, 429, 404, 200, 501, 500]], [429, 500, 503]),
            ([[]], []),
            ([[501, 505, 600, 499]], []),
            ([[599, 408, 500, 429]], [408, 429, 500, 599]),
            ([[408, 408, 407]], [408]),
            ([[504, 502, 502]], [502, 504]),
        ],
    ),
    Task(
        "batches",
        "작업 일괄 분배",
        "jobs, size",
        "Split the list jobs into consecutive sublists of at most size elements, preserving order. "
        "Keep a short final batch. If integer size <= 0 return [].",
        [
            ([[1, 2, 3, 4, 5], 2], [[1, 2], [3, 4], [5]]),
            ([[], 4], []),
            ([[1, 2], 0], []),
            ([[1], -2], []),
            ([[7, 8], 4], [[7, 8]]),
            ([[3, 3], 1], [[3], [3]]),
        ],
    ),
    Task(
        "window",
        "최대 부하 구간",
        "loads, k",
        "Given a list of signed integers loads and integer k, return the earliest zero-based starting "
        "index of a contiguous window of length k with maximum sum. Return None if k <= 0 or k > len(loads).",
        [
            ([[4, 9, 1, 10, 8], 2], 3),
            ([[1, 2, 1, 2], 2], 0),
            ([[-8, -2, -3], 1], 1),
            ([[2], 0], None),
            ([[], 1], None),
            ([[1, 5], 3], None),
            ([[6, 5], 2], 0),
        ],
    ),
]
INDEX = {t.key: t for t in TASKS}


def selected(keys: list[str]) -> list[Task]:
    if (
        not keys
        or len(keys) > len(TASKS)
        or len(set(keys)) != len(keys)
        or not set(keys) <= INDEX.keys()
    ):
        raise ValueError("invalid task selection")
    return [INDEX[k] for k in keys]
