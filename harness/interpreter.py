"""A bounded expression language with Python syntax. Never execute generated source."""

import ast
import json
import math
import operator as op
import statistics
import sys

OPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv,
    ast.Mod: op.mod,
    ast.USub: op.neg,
    ast.UAdd: op.pos,
    ast.Not: op.not_,
    ast.Eq: op.eq,
    ast.NotEq: op.ne,
    ast.Gt: op.gt,
    ast.GtE: op.ge,
    ast.Lt: op.lt,
    ast.LtE: op.le,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
    ast.Is: op.is_,
    ast.IsNot: op.is_not,
}
BUILTINS = {
    "len": len,
    "int": int,
    "float": float,
    "str": str,
    "bool": bool,
    "abs": abs,
    "round": round,
    "ceil": math.ceil,
    "floor": math.floor,
    "median": statistics.median,
    "min": min,
    "max": max,
    "sorted": sorted,
    "sum": sum,
    "all": all,
    "any": any,
    "enumerate": lambda *a: list(enumerate(*a)),
    "list": list,
    "tuple": tuple,
    "set": set,
    "reversed": lambda a: list(reversed(a)),
    "zip": lambda *a: list(zip(*a, strict=False)),
    "ord": ord,
    "chr": chr,
}
SAFE_METHODS = {
    str: {"lower", "upper", "strip", "startswith", "endswith", "split", "join", "count", "index"},
    tuple: {"index", "count"},
    list: {"index", "count"},
    dict: {"get", "keys", "values", "items"},
}


def check(x, level=0, budget=None):
    if budget is None:
        budget = [2048]
    budget[0] -= 1
    if level > 8 or budget[0] < 0:
        raise ValueError("complexity limit")
    if x is None or isinstance(x, bool):
        return x
    if type(x) in (int, float):
        if abs(x) > 10**13 or not math.isfinite(x):
            raise ValueError("number limit")
    elif isinstance(x, str):
        if len(x) > 1024:
            raise ValueError("text limit")
    elif type(x) in (list, tuple, set, dict):
        if len(x) > 256:
            raise ValueError("length limit")
        for v in x:
            check(v, level + 1, budget)
            if type(x) is dict:
                check(x[v], level + 1, budget)
    else:
        raise ValueError("bad type")
    return x


def bind(target, val, scope):
    if isinstance(target, ast.Name):
        scope[target.id] = val
    elif isinstance(target, (ast.Tuple, ast.List)):
        for t, v in zip(target.elts, val, strict=True):
            bind(t, v, scope)
    else:
        raise TypeError("target")


class Expression:
    def __init__(self, source):
        if not isinstance(source, str) or len(source) > 820:
            raise ValueError("source length")
        self.tree = ast.parse(source.strip(), mode="eval").body
        if sum(1 for _ in ast.walk(self.tree)) > 180:
            raise ValueError("tree limit")
        self.remaining = 12000

    def read(self, node, env):
        self.remaining -= 1
        if self.remaining < 0:
            raise ValueError("step limit")
        return check(self.walk(node, env))

    def items(self, node, env):
        """Consume one bounded comprehension. next() must short-circuit unused elements."""
        if len(node.generators) != 1:
            raise ValueError("one comprehension clause")
        it = node.generators[0]
        for value in self.read(it.iter, env):
            inner = env.copy()
            bind(it.target, value, inner)
            if all(self.read(c, inner) for c in it.ifs):
                yield self.read(node.elt, inner)

    def walk(self, n, env):
        def ev(node):
            return self.read(node, env)

        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in env:
                raise NameError(n.id)
            return env[n.id]
        if isinstance(n, (ast.List, ast.Tuple, ast.Set)):
            return {ast.List: list, ast.Tuple: tuple, ast.Set: set}[type(n)](map(ev, n.elts))
        if isinstance(n, ast.Dict):
            return {ev(k): ev(v) for k, v in zip(n.keys, n.values, strict=True)}
        if isinstance(n, ast.IfExp):
            return ev(n.body if ev(n.test) else n.orelse)
        if isinstance(n, ast.UnaryOp):
            return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.BoolOp):
            for item in n.values:
                value = ev(item)
                if bool(value) == isinstance(n.op, ast.Or):
                    break
            return value
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, (ast.Mod, ast.Mult)) and not all(
                type(x) in (int, float, bool) for x in (a, b)
            ):
                raise ValueError("numbers only")
            return OPS[type(n.op)](a, b)
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for operation, child in zip(n.ops, n.comparators, strict=True):
                right = ev(child)
                if not OPS[type(operation)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.Subscript):
            x = ev(n.value)
            if isinstance(n.slice, ast.Slice):
                return x[
                    slice(*(ev(a) if a else None for a in (n.slice.lower, n.slice.upper, n.slice.step)))
                ]
            return x[ev(n.slice)]
        if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
            result = []
            for value in self.items(n, env):
                result.append(value)
                if len(result) > 256:
                    raise ValueError("length limit")
            return set(result) if isinstance(n, ast.SetComp) else result
        if isinstance(n, ast.Call):

            def callback(node):
                if isinstance(node, ast.Name) and node.id in ("len", "str", "int", "bool", "abs"):
                    return BUILTINS[node.id]
                if (
                    isinstance(node, ast.Lambda)
                    and len(node.args.args) == 1
                    and not (
                        node.args.defaults
                        or node.args.vararg
                        or node.args.kwarg
                        or node.args.kwonlyargs
                        or node.args.posonlyargs
                    )
                ):
                    return lambda v: self.read(node.body, {**env, node.args.args[0].arg: v})
                raise ValueError("invalid callback")

            if any(k.arg not in ("key", "reverse", "default") for k in n.keywords):
                raise ValueError("keyword")
            kw = {k.arg: (callback(k.value) if k.arg == "key" else ev(k.value)) for k in n.keywords}
            func = n.func
            if isinstance(func, ast.Name):
                if func.id == "next" and not kw and len(n.args) in (1, 2):
                    source = n.args[0]
                    if isinstance(source, ast.GeneratorExp):
                        values = self.items(source, env)
                    elif (
                        isinstance(source, ast.Call)
                        and isinstance(source.func, ast.Name)
                        and source.func.id in ("iter", "map", "filter", "enumerate", "zip", "reversed")
                    ):
                        if source.func.id == "iter":
                            if len(source.args) != 1 or source.keywords:
                                raise ValueError("iter arguments")
                            values = iter(ev(source.args[0]))
                        else:
                            values = iter(ev(source))
                    else:
                        raise TypeError("iterator required")
                    return next(values, ev(n.args[1])) if len(n.args) == 2 else next(values)
                if func.id in ("map", "filter") and len(n.args) == 2 and not kw:
                    return list(
                        (map if func.id == "map" else filter)(callback(n.args[0]), ev(n.args[1]))
                    )
                if func.id == "range" and not kw:
                    r = range(*map(ev, n.args))
                    if len(r) > 256:
                        raise ValueError("range limit")
                    return list(r)
                if func.id not in BUILTINS:
                    raise NameError(func.id)
                return BUILTINS[func.id](*map(ev, n.args), **kw)
            if isinstance(func, ast.Attribute):
                if isinstance(func.value, ast.Name):
                    named = {
                        ("math", "ceil"): math.ceil,
                        ("math", "floor"): math.floor,
                        ("dict", "fromkeys"): dict.fromkeys,
                        ("statistics", "median"): statistics.median,
                    }
                    if (func.value.id, func.attr) in named:
                        return named[(func.value.id, func.attr)](*map(ev, n.args), **kw)
                obj = ev(func.value)
                if func.attr not in SAFE_METHODS.get(type(obj), ()):
                    raise ValueError("method")
                result = getattr(obj, func.attr)(*map(ev, n.args), **kw)
                return list(result) if func.attr in ("keys", "items", "values") else result
        raise ValueError("unsupported expression")


def same(a, b):
    if type(a) in (int, float) and type(b) in (int, float):
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-8)
    if type(a) is not type(b):
        return False
    if type(a) is list:
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def grade(source, params, rows):
    out = []
    for args, expect in rows:
        row = {"args": args, "expected": expect, "passed": False}
        try:
            expr = Expression(source)
            value = expr.read(expr.tree, dict(zip(params, check(args), strict=True)))
            if type(value) in (set, tuple, dict) or len(json.dumps(value, ensure_ascii=False)) > 1200:
                raise ValueError("output type or size")
            row.update(actual=value, passed=same(value, expect))
        except NameError as exc:
            row["error"] = "NameError"
            row["diagnostic"] = (
                f"Undefined name {str(exc)[:48]}. Use only inputs {', '.join(params)} and permitted builtins. No imports."
            )
        except (
            ArithmeticError,
            LookupError,
            TypeError,
            ValueError,
            SyntaxError,
            RecursionError,
            StopIteration,
        ) as exc:
            row["error"] = type(exc).__name__
        out.append(row)
    return out


if __name__ == "__main__":
    data = json.loads(sys.stdin.buffer.read(32768))
    print(json.dumps(grade(**data), ensure_ascii=True, allow_nan=False))
