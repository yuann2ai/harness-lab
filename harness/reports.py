"""Write durable local reports and generate portable CSV, JSONL and source bundles."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
import zipfile
from pathlib import Path

from .flow import now
from .models import REVISION, TAGS
from .suite import INDEX, VERSION


def dumps(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def report_files(run):
    name = run["id"]
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "run_id",
            "mode",
            "task",
            "tests",
            "initial_correct",
            "final_correct",
            "initial_pass",
            "final_pass",
            "repair",
            "initial_ms",
            "final_ms",
            "initial_tokens",
            "final_tokens",
        ]
    )
    for r in run["cases"]:
        a, b = r["first"], r["final"]
        writer.writerow(
            [
                name,
                run["mode"],
                r["key"],
                a["total"],
                a["correct"],
                b["correct"],
                int(a["passed"]),
                int(b["passed"]),
                int(r["repaired"]),
                a["wall_ms"],
                b["wall_ms"],
                a["tokens"],
                b["tokens"],
            ]
        )
    return {
        "report.json": dumps(run),
        "traces.jsonl": "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in run["spans"]),
        "metrics.csv": output.getvalue(),
    }


def bundle(run):
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in report_files(run).items():
            z.writestr(name, body)
        z.writestr(
            "README.txt",
            "Harness Lab · "
            + run["mode"]
            + "\nReview all generated expressions before use. Drafts are text, not executable scripts.\n",
        )
        for r in run["cases"]:
            task = INDEX[r["key"]]
            for v in ("first", "final"):
                body = f"def {task.signature}:\n    return {r[v]['expression']}\n"
                z.writestr(f"cases/{task.key}/{v}.py.txt", body)
            z.writestr(
                f"cases/{task.key}/checks.json",
                dumps({"fixed": r["final"]["tests"], "advisory": r["final"]["exploratory"]}),
            )
    return mem.getvalue()


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.data = {}
        self.current = None
        seed = Path(__file__).resolve().parents[1] / "evidence" / "report.json"
        for file in ([seed] if seed.is_file() else []) + list(self.root.glob("*.json")):
            try:
                r = json.loads(file.read_text(encoding="utf-8"))
                if not re.fullmatch(r"[a-f0-9]{16}", r["id"]):
                    continue
                if r["status"] == "running":
                    r.update(status="error", error="Interrupted", finished=now())
                    self.save(r)
                self.data[r["id"]] = r
            except (KeyError, TypeError, ValueError, OSError):
                continue

    def save(self, r):
        temp = self.root / (r["id"] + ".part")
        temp.write_text(dumps(r), encoding="utf-8")
        temp.replace(self.root / (r["id"] + ".json"))

    def history(self):
        return [
            {
                k: r.get(k)
                for k in ("id", "mode", "created", "status", "metrics", "keys", "duration_ms", "error")
            }
            for r in sorted(self.data.values(), key=lambda r: r["created"], reverse=True)
        ]

    def new(self, mode, keys, nodes):
        if self.current:
            raise RuntimeError("busy")
        rid = uuid.uuid4().hex[:16]
        rec = {
            "version": 1,
            "id": rid,
            "mode": mode,
            "keys": keys,
            "created": now(),
            "status": "running",
            "cases": [],
            "spans": [],
            "nodes": nodes if mode == "live" else [],
            "suite": VERSION,
            "prompts": REVISION,
            "metrics": None,
            "models": TAGS if mode == "live" else {},
            "settings": {"temperature": 0, "seed": 42, "num_ctx": 4096, "max_repairs": 1}
            if mode == "live"
            else {},
        }
        self.save(rec)
        self.data[rid] = rec
        self.current = rid
        return rid

    def update(self, rid, event):
        if self.current != rid:
            return
        r = self.data[rid]
        typ = event["type"]
        if typ == "start":
            r.update(started=event["started"], suite=event["suite"], prompts=event["prompts"])
        elif typ == "span":
            span = event["span"]
            rows = r["spans"]
            for i, old in enumerate(rows):
                if old["id"] == span["id"]:
                    rows[i] = span
                    break
            else:
                rows.append(span)
        elif typ == "case":
            r["cases"].append(event["row"])
            r["metrics"] = event["metrics"]
        elif typ == "complete":
            r.update(
                status="done",
                **{k: event[k] for k in ("summary", "duration_ms", "finished", "total_tokens")},
            )
            self.current = None
        elif typ == "error":
            r.update(status="error", error=event["error"], finished=now())
            for span in r["spans"]:
                if span["status"] == "running":
                    span.update(status="error", error=r["error"])
            self.current = None
        else:
            raise ValueError("unknown event")
        if typ != "span" or event["span"]["status"] != "running":
            self.save(r)
