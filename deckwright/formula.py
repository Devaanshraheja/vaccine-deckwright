"""Safe arithmetic over fact ids, and its translation to an Excel formula."""
from __future__ import annotations

import ast
import operator
import re
from typing import Callable, Dict, List

_OPS: Dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}

FACT_ID = re.compile(r"\b[A-Z]\d+\b")


class FormulaError(ValueError):
    pass


def inputs(formula: str) -> List[str]:
    """Fact ids a formula uses, in order of first appearance."""
    seen: List[str] = []
    for fid in FACT_ID.findall(formula):
        if fid not in seen:
            seen.append(fid)
    return seen


def evaluate(formula: str, values: Dict[str, float]) -> float:
    """Evaluate ``formula`` with only numbers, fact ids, + - * / ** and brackets."""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"cannot parse '{formula}'") from exc

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise FormulaError(f"unknown fact '{node.id}'")
            return values[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        raise FormulaError(f"'{formula}' uses something other than + - * / ** and brackets")

    try:
        return walk(tree)
    except ZeroDivisionError as exc:
        raise FormulaError(f"'{formula}' divides by zero") from exc


def to_excel(formula: str, cell_of: Dict[str, str]) -> str:
    """'(F2 - F1) / F1' -> '=(Facts!D3-Facts!D2)/Facts!D2' given a map of fact id -> cell."""
    excel = FACT_ID.sub(lambda m: cell_of.get(m.group(0), m.group(0)), formula)
    return "=" + excel.replace("**", "^").replace(" ", "")
