"""Finite model probes for a release check. No service ports, files or model tools.

One request per line. Each frame is a prefix plus UTF-8 JSON represented as hex,
so paired terminals cannot interpret quotes, newlines or code in generated text.
The request type, model and input task are checked by the same client as live jobs.
"""

from __future__ import annotations

import argparse
import json
import sys

from .models import ACTIONS, infer, status
from .suite import INDEX


def frame(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode().hex()


def decode(payload):
    if len(payload) > 20000:
        raise ValueError("oversized probe")
    value = json.loads(bytes.fromhex(payload))
    if not isinstance(value, dict):
        raise TypeError("expected object")
    return value


def probe(role, request):
    phase = request["phase"]
    if ACTIONS.get(phase) != role or request["key"] not in INDEX:
        raise ValueError("wrong probe")
    if not isinstance(request["context"], dict):
        raise TypeError("context must be a mapping")
    return infer(role, phase, request["key"], request["context"])


def main():
    parser = argparse.ArgumentParser(description="Bounded structured model check on stdin")
    parser.add_argument("role", choices=["lead", "coder", "reviewer"])
    role = parser.parse_args().role
    print("HLREADY_" + frame(status(role)) + "_END", flush=True)
    for _ in range(32):
        line = sys.stdin.readline(21000).strip()
        if not line or line == "HLDONE":
            break
        seq, sep, body = line.partition("_")
        if not sep or not seq.startswith("HLQ") or not seq[3:].isdigit():
            break
        try:
            data = probe(role, decode(body))
        except Exception as exc:  # noqa: BLE001 - only an error class goes back across the terminal
            data = {"error": type(exc).__name__}
        print("HLR" + seq[3:] + "_" + frame(data) + "_END", flush=True)


if __name__ == "__main__":
    main()
