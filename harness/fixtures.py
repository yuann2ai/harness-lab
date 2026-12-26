"""Handwritten scenarios for exercising the workflow on a laptop with no models.
Never fed to Ollama or used to repair live responses.
"""

from .suite import INDEX

EXPRESSIONS = {
    "pick": (
        "max(nodes, key=lambda n:n[2])[0]",
        "min(((-n[2],n[0]) for n in nodes if n[1]),default=(0,None))[1]",
    ),
    "latency": (
        "sorted(ms)[len(ms)//2]",
        "(sorted(ms)[(len(ms)-1)//2]+sorted(ms)[len(ms)//2])/2 if ms else None",
    ),
    "dedupe": (None, "list(dict.fromkeys(ids))"),
    "clip": (None, "[min(hi,max(lo,n)) for n in counts]"),
    "streak": (None, "max(map(len,''.join(map(str,flags)).split('0')))"),
    "p95": (
        "sorted(samples)[int(0.95*len(samples))] if samples else None",
        "sorted(samples)[(95*len(samples)-1)//100] if samples else None",
    ),
    "charge": (None, "((tokens+999)//1000)*rate"),
    "retryable": (
        None,
        "sorted({c for c in codes if c in (408,429) or 500<=c<=599 and c not in (501,505)})",
    ),
    "batches": (None, "[jobs[i:i+size] for i in range(0,len(jobs),size)] if size>0 else []"),
    "window": (
        "max(range(len(loads)-k+1),key=lambda i:sum(loads[i:i+k]))",
        "max(range(len(loads)-k+1),key=lambda i:sum(loads[i:i+k])) if 0<k<=len(loads) else None",
    ),
}


def respond(action, key):
    import json

    task = INDEX[key]
    a, b = EXPRESSIONS[key]
    args, expected = task.cases[0]
    val = {
        "plan": {
            "approach": "과제 계약과 반환 형식을 확인합니다.",
            "boundary": "빈 값과 경계 조건을 확인합니다.",
        },
        "design": {
            "args_json": json.dumps(args),
            "expected_json": json.dumps(expected),
            "reason": "절차 점검용 예시입니다.",
        },
        "build": {"expression": a or b},
        "review": {"verdict": not a, "note": "예시 검토 의견입니다. 고정 테스트 결과로 판정합니다."},
        "repair": {"expression": b},
        "summary": {
            "conclusion": "미리 작성한 응답으로 동작을 확인했습니다.",
            "follow_up": "실제 모델 성능은 실측 모드에서 확인하세요.",
        },
    }[action]
    return {"data": val, "input": 0, "output": 0, "load_ms": 0, "inference_ms": 0}
