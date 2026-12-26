"""Spawn the data-only expression interpreter with no site packages or inherited app secrets."""

import json
import os
import subprocess
import sys
from pathlib import Path


def grade(task, expression, design):
    rows = list(task.cases)
    try:
        args = json.loads(design["args_json"])
        expected = json.loads(design["expected_json"])
        if type(args) is list and len(args) == len(task.names):
            json.dumps([args, expected], allow_nan=False)
            rows.append((args, expected))
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    request = json.dumps(
        {"source": expression, "params": task.names, "rows": rows}, allow_nan=False
    ).encode()
    env = {
        k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP") if k in os.environ
    }
    output = subprocess.run(
        [sys.executable, "-I", "-S", str(Path(__file__).with_name("interpreter.py"))],
        input=request,
        capture_output=True,
        timeout=4,
        check=True,
        env=env,
    )
    checks = json.loads(output.stdout)
    n = len(task.cases)
    fixed = checks[:n]
    return {
        "expression": expression,
        "passed": all(c["passed"] for c in fixed),
        "correct": sum(c["passed"] for c in fixed),
        "total": n,
        "tests": fixed,
        "exploratory": checks[n] if len(checks) > n else None,
    }
