"""Validate and render a restricted, stateless balancing-control expression."""

from __future__ import annotations

import math
import re
from typing import Any


INSTRUCTIONS = (
    "Design a stateless four-cell balancing control law for simulation. "
    "For each cell, calculate a requested nonnegative current in amperes from "
    "the four fractional SOC values. The output is capped per cell. "
    "Return a JSON object with exactly these fields: expression, "
    "gain_amps_per_soc, max_current_amps, explanation. expression is a "
    "postfix list of 1 to 31 string tokens. Available operands are soc "
    "(current cell SOC), mean, minimum, maximum, gain, and numeric literals "
    "from -1000 to 1000. Binary operators are add, sub, mul, min, max, gt, "
    "and lt; unary operator is abs. Comparisons produce 0 or 1. "
    "The expression must leave exactly one value on the stack; its result "
    "is clamped to [0, max_current_amps]. Gain must be 1 to 1000, cap "
    "0.1 to 10, and explanation must be brief. "
    "Design an actual control law, not source code. Do not output code. "
    "The cap limits requested current, not measured current or hardware safety."
)
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "expression": {"type": "ARRAY", "items": {"type": "STRING"}},
        "gain_amps_per_soc": {"type": "NUMBER"},
        "max_current_amps": {"type": "NUMBER"},
        "explanation": {"type": "STRING"},
    },
    "required": ["expression", "gain_amps_per_soc", "max_current_amps", "explanation"],
    "propertyOrdering": ["expression", "gain_amps_per_soc", "max_current_amps", "explanation"],
}
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_OPERANDS = {
    "soc": "SOC(i)",
    "mean": "meanSOC",
    "minimum": "minSOC",
    "maximum": "maxSOC",
    "gain": "Controller_Gain",
}
_BINARY = {
    "add": "+",
    "sub": "-",
    "mul": "*",
    "gt": ">",
    "lt": "<",
}


def design_instructions(reference: str | None = None) -> str:
    if reference is None:
        return INSTRUCTIONS
    if reference not in {"mean", "minimum"}:
        raise ValueError("Reference must be mean or minimum.")
    other = "minimum" if reference == "mean" else "mean"
    return (
        INSTRUCTIONS
        + f" The expression must use {reference} and must not use {other}."
    )


def _render_expression(expression: object) -> str:
    if not isinstance(expression, list) or not 1 <= len(expression) <= 31:
        raise ValueError("Expression must contain 1 to 31 tokens.")
    stack: list[str] = []
    for token in expression:
        if not isinstance(token, str):
            raise ValueError("Every expression token must be a string.")
        if token in _OPERANDS:
            stack.append(_OPERANDS[token])
        elif _NUMBER.fullmatch(token) and len(token) <= 32:
            value = float(token)
            if not math.isfinite(value) or abs(value) > 1000:
                raise ValueError("Numeric literals must be between -1000 and 1000.")
            stack.append(format(value, ".17g"))
        elif token == "abs":
            if not stack:
                raise ValueError("Expression stack underflow.")
            stack.append(f"abs({stack.pop()})")
        elif token in _BINARY or token in {"min", "max"}:
            if len(stack) < 2:
                raise ValueError("Expression stack underflow.")
            right, left = stack.pop(), stack.pop()
            if token in _BINARY:
                stack.append(f"({left} {_BINARY[token]} {right})")
            else:
                stack.append(f"{token}({left}, {right})")
        else:
            raise ValueError(f"Unknown expression token: {token!r}.")
    if len(stack) != 1:
        raise ValueError("Expression must leave exactly one value on the stack.")
    return stack[0]


def validate_design(value: object, *, reference: str | None = None) -> dict[str, Any]:
    from optimizer.contracts import validate_candidate

    if not isinstance(value, dict) or set(value) != {
        "expression", "gain_amps_per_soc", "max_current_amps", "explanation",
    }:
        raise ValueError("Design must have exactly the requested four fields.")
    _render_expression(value["expression"])
    if reference is not None:
        design_instructions(reference)
        other = "minimum" if reference == "mean" else "mean"
        if reference not in value["expression"] or other in value["expression"]:
            raise ValueError(f"Expression must use {reference} and not {other}.")
    candidate = validate_candidate({key: value[key] for key in (
        "gain_amps_per_soc", "max_current_amps", "explanation",
    )})
    return {"expression": value["expression"].copy(), **candidate}


def render_matlab(value: object) -> str:
    design = validate_design(value)
    expression = _render_expression(design["expression"])
    return (
        "function I_cmd = fcn(SOC, Controller_Gain, Controller_Current_Cap)\n"
        "assert(isfinite(Controller_Gain) && Controller_Gain >= 1 && Controller_Gain <= 1000);\n"
        "assert(isfinite(Controller_Current_Cap) && Controller_Current_Cap >= 0.1 && Controller_Current_Cap <= 10);\n"
        "SOC = SOC(:);\n"
        "meanSOC = sum(SOC) / 4;\n"
        "minSOC = min(SOC);\n"
        "maxSOC = max(SOC);\n"
        "I_cmd = zeros(4, 1);\n"
        "for i = 1:4\n"
        f"    command = {expression};\n"
        "    assert(isfinite(command));\n"
        "    I_cmd(i) = min(Controller_Current_Cap, max(0, command));\n"
        "end\n"
        "end\n"
    )
