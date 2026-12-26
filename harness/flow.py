"""LangGraph fan-out, join, one repair, and a final independent test verdict."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from time import perf_counter
from typing import TypedDict

from . import grade as scoring
from .metrics import metrics, total_tokens
from .models import ACTIONS, REVISION, TAGS, repair_context
from .suite import VERSION, selected


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class State(TypedDict, total=False):
    key: str
    plan: dict
    build: dict
    design: dict
    review: dict
    first: dict
    repair: dict
    final: dict


class Run:
    def __init__(self, rid, mode, call, emit):
        self.id = rid
        self.mode = mode
        self.call = call
        self.emit = emit
        self.start = perf_counter()
        self.completed = []
        self.parents = {}

    def elapsed(self):
        return round(1000 * (perf_counter() - self.start))

    async def span(self, key, phase, context, prev=(), evaluate=None):
        role = ACTIONS.get(phase, "eval")
        fact = {
            "id": uuid.uuid4().hex[:16],
            "trace_id": self.id,
            "task": key,
            "phase": phase,
            "agent": role,
            "model": ("fixture" if self.mode == "fixture" else TAGS[role])
            if role != "eval"
            else "fixed-tests",
            "start_ms": self.elapsed(),
            "at": now(),
            "status": "running",
            "input": 0,
            "output": 0,
            "parents": [self.parents[(key, p)] for p in prev],
        }
        if phase == "summary":
            fact["parents"] = [
                v
                for (k, p), v in self.parents.items()
                if p in {"grade", "recheck"} and (p == "recheck" or (k, "recheck") not in self.parents)
            ]
        await self.emit({"type": "span", "span": dict(fact)})
        try:
            if evaluate:
                result = await asyncio.to_thread(scoring.grade, *evaluate)
                fact.update(correct=result["correct"], tests=result["total"], passed=result["passed"])
            else:
                reply = await self.call(role, phase, key, context)
                result = reply["data"]
                fact.update({k: reply[k] for k in ("input", "output", "load_ms", "inference_ms")})
                if reply.get("warning"):
                    fact["warning"] = reply["warning"]
            fact["status"] = "done"
            self.parents[(key, phase)] = fact["id"]
            return result
        except BaseException as exc:
            fact.update(status="error", error=type(exc).__name__)
            raise
        finally:
            fact["duration_ms"] = self.elapsed() - fact["start_ms"]
            self.completed.append(fact)
            await self.emit({"type": "span", "span": fact})

    def graph(self, task):
        from langgraph.graph import END, START, StateGraph

        g = StateGraph(State)
        key = task.key

        async def plan(s):
            return {"plan": await self.span(key, "plan", {})}

        async def build(s):
            return {"build": await self.span(key, "build", s["plan"], ["plan"])}

        async def design(s):
            return {"design": await self.span(key, "design", {"check": s["plan"]["boundary"]}, ["plan"])}

        async def review(s):
            return {
                "review": await self.span(
                    key, "review", {**s["build"], "probe": s["design"]}, ["build", "design"]
                )
            }

        async def grade(s):
            first = await self.span(
                key, "grade", {}, ["review"], (task, s["build"]["expression"], s["design"])
            )
            return {"first": first}

        async def repair(s):
            fail = next(c for c in s["first"]["tests"] if not c["passed"])
            return {
                "repair": await self.span(
                    key,
                    "repair",
                    repair_context(task, s["build"]["expression"], fail, s["review"]),
                    ["grade"],
                )
            }

        async def recheck(s):
            final = await self.span(
                key, "recheck", {}, ["repair"], (task, s["repair"]["expression"], s["design"])
            )
            return {"final": final}

        for node in [plan, build, design, review, grade, repair, recheck]:
            g.add_node(node)
        g.add_edge(START, "plan")
        g.add_edge("plan", "build")
        g.add_edge("plan", "design")
        g.add_edge(["build", "design"], "review")
        g.add_edge("review", "grade")
        g.add_conditional_edges(
            "grade",
            lambda s: "done" if s["first"]["passed"] else "retry",
            {"done": END, "retry": "repair"},
        )
        g.add_edge("repair", "recheck")
        g.add_edge("recheck", END)
        return g.compile()

    async def execute(self, keys):
        tasks = selected(keys)
        self.start = perf_counter()
        await self.emit({"type": "start", "started": now(), "suite": VERSION, "prompts": REVISION})
        rows = []
        for task in tasks:
            app = self.graph(task)
            index = len(self.completed)
            state = await app.ainvoke({"key": task.key}, {"recursion_limit": 12})
            trace = self.completed[index:]

            def stats(phase, test, trace=trace):
                stop = next(i for i, s in enumerate(trace) if s["phase"] == phase)
                e = trace[stop]
                return {
                    **test,
                    "tokens": sum(total_tokens(p) for p in trace[: stop + 1]),
                    "wall_ms": e["start_ms"] + e["duration_ms"] - trace[0]["start_ms"],
                }

            first = stats("grade", state["first"])
            final = stats("recheck", state["final"]) if "final" in state else first
            row = {
                **task.info(),
                "plan": state["plan"],
                "design": state["design"],
                "review": state["review"],
                "first": first,
                "final": final,
                "repaired": "final" in state,
            }
            rows.append(row)
            await self.emit({"type": "case", "row": row, "metrics": metrics(rows)})
        totals = metrics(rows)
        summary = await self.span(
            tasks[-1].key,
            "summary",
            {
                "task_count": len(rows),
                "passed_before": totals["initial"]["passed"],
                "passed_after": totals["final"]["passed"],
                "still_failing": [r["key"] for r in rows if not r["final"]["passed"]],
            },
        )
        await self.emit(
            {
                "type": "complete",
                "summary": summary,
                "duration_ms": self.elapsed(),
                "finished": now(),
                "total_tokens": sum(total_tokens(s) for s in self.completed),
            }
        )


async def fixture_call(role, phase, key, context):
    from .fixtures import respond

    return respond(phase, key)
