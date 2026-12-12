"""Preview and bind a named length to a restricted native expression."""

import math
import re
from typing import Literal
from pydantic import StrictFloat

from native_sketch import live_target
from solidedge_mcp.backends.errors import error_result
from solidedge_mcp.backends.value_units import units_of
from solidedge_mcp.managers import query_manager

NAME = r"[A-Za-z_][A-Za-z_0-9]{0,127}"
EXPRESSION = re.compile(
    rf"({NAME})(?:[ \t]*(?:([+-])[ \t]*({NAME})|([*/])[ \t]*([1-9][0-9]{{0,5}})))?"
)


def parse(text):
    """One named length, two lengths, or a length scaled by an integer."""
    match = EXPRESSION.fullmatch(text.strip(" \t"))
    if not match:
        raise ValueError("Expected A, A + B, A - B, A * N or A / N")
    left, add, right, scale, number = match.groups()
    if scale:
        return (left, scale, int(number))
    return (left, add, right)


def render(expr):
    a, op, b = expr
    return f"{a} {op} {b}" if op else a


def read_length(variables, name):
    var = query_manager._find_variable(variables, name)
    if var is None or var.DisplayName != name:
        raise ValueError(f"Unknown or noncanonical variable name: {name}")
    if units_of(var).get("units") != "distance":
        raise ValueError(f"{name} must be a distance")
    value = var.Value
    formula = var.Formula
    if (
        isinstance(value, bool)
        or not math.isfinite(value)
        or value <= 0
        or not isinstance(formula, str)
    ):
        raise ValueError(f"Expected a readable positive length: {name}")
    return dict(value_m=value, formula=formula.strip())


def near(a, b):
    return math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-10)


def plan_link(variables, target, formula, expected_m):
    if (
        not re.fullmatch(NAME, target)
        or isinstance(expected_m, bool)
        or not math.isfinite(expected_m)
        or expected_m <= 0
    ):
        raise ValueError(
            "Supply a target identifier and positive finite expected length in metres"
        )
    expr = parse(formula)
    before = read_length(variables, target)
    if before["formula"]:
        raise ValueError("Target already has a formula")
    if not near(before["value_m"], expected_m):
        raise ValueError("Target length changed")
    visiting = {target.casefold()}
    sources = {}

    def resolve(name):
        key = name.casefold()
        if key in visiting:
            raise ValueError(f"Circular dependency involving {name}")
        if name in sources:
            return sources[name]["value_m"]
        if len(visiting) > 32 or len(sources) + len(visiting) > 128:
            raise ValueError("Dependency graph exceeds inspection limits")
        visiting.add(key)
        data = read_length(variables, name)
        if data["formula"]:
            derived = evaluate(parse(data["formula"]))
            if not near(derived, data["value_m"]):
                raise ValueError(f"Stale calculation for {name}")
        visiting.remove(key)
        sources[name] = data
        return data["value_m"]

    def evaluate(parts):
        left, op, right = parts
        a = resolve(left)
        if op == "+":
            return a + resolve(right)
        if op == "-":
            return a - resolve(right)
        if op == "*":
            return a * right
        if op == "/":
            return a / right
        return a

    result = evaluate(expr)
    if result <= 0 or not near(result, before["value_m"]):
        raise ValueError("Expression must preserve the present positive target length")
    return dict(
        target=target, formula=render(expr), value_m=before["value_m"], sources=sources
    )


def se_link_dimension(
    target_token: str,
    target: str,
    formula: str,
    expected_m: StrictFloat,
    action: Literal["preview", "apply"] = "preview",
) -> dict:
    """Preview or apply a value-preserving link to an independent positive Ordered Part length. Use exact display names. Accept A, A + B, A - B, A * N or A / N with positive integer N. expected_m is the current target length in metres. After applying, change independent sources only and verify the regenerated geometry."""
    if action not in ("preview", "apply"):
        raise ValueError("Invalid action")
    variables = live_target(target_token).Variables
    plan = plan_link(variables, target, formula, expected_m)
    if action == "preview":
        return dict(status="preview", **plan)
    variables = live_target(target_token).Variables
    if plan_link(variables, target, formula, expected_m) != plan:
        raise ValueError("Dependency state changed before write")
    live_target(target_token)
    try:
        variables.Edit(target, plan["formula"])
        current = live_target(target_token).Variables
        after = read_length(current, target)
        if parse(after["formula"]) != parse(plan["formula"]) or not near(
            after["value_m"], plan["value_m"]
        ):
            raise RuntimeError("Stored formula or calculated value differs from plan")
        if any(read_length(current, n) != v for n, v in plan["sources"].items()):
            raise RuntimeError("Source state changed during link")
        live_target(target_token)
        return dict(status="linked", stored_formula=after["formula"], **plan)
    except Exception as exc:
        return dict(
            error_result(exc),
            recovery_required=True,
            target=target,
            attempted_formula=plan["formula"],
        )
