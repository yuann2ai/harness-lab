"""Bounded, typed advisory cases. No reference answers or fixed inputs enter these schemas."""

import json

INT = {"type": "integer"}
TEXT = {"type": "string", "maxLength": 10}
NODE = {
    "type": "object",
    "properties": {"name": TEXT, "online": {"type": "boolean"}, "free_MB": INT},
    "required": ["name", "online", "free_MB"],
    "additionalProperties": False,
}


def array(item):
    return {"type": "array", "items": item, "maxItems": 4}


def nullable(item):
    return {"anyOf": [item, {"type": "null"}]}


INTS = array(INT)
SCHEMAS = {
    "pick": ([array(NODE)], nullable(TEXT)),
    "latency": ([INTS], nullable({"type": "number"})),
    "dedupe": ([array(TEXT)], array(TEXT)),
    "clip": ([INTS, INT, INT], INTS),
    "streak": ([array({"type": "integer", "enum": [0, 1]})], INT),
    "p95": ([INTS], nullable(INT)),
    "charge": ([INT, INT], INT),
    "retryable": ([INTS], INTS),
    "batches": ([INTS, INT], array(INTS)),
    "window": ([INTS, INT], nullable(INT)),
}


def schema(task):
    inputs, result = SCHEMAS[task.key]
    props = dict(zip(task.names, inputs, strict=True))
    props.update(expected=result, reason={"type": "string", "maxLength": 90})
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def unpack(task, content):
    raw = json.loads(content)
    if not isinstance(raw, dict):
        raise TypeError("invalid test case")
    args = [raw[n] for n in task.names]
    if task.key == "pick":
        args = [[[node["name"], node["online"], node["free_MB"]] for node in args[0]]]
    result = {
        "args_json": json.dumps(args, allow_nan=False, ensure_ascii=False),
        "expected_json": json.dumps(raw["expected"], allow_nan=False, ensure_ascii=False),
        "reason": raw["reason"],
    }
    if not all(isinstance(v, str) and len(v.encode("utf-8")) <= 1024 for v in result.values()):
        raise ValueError("invalid advisory content")
    return result
