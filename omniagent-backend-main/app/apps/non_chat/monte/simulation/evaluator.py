"""Safe formula evaluator for FormulaNodes.

Formulas are Python arithmetic expressions where variable names are upstream
node labels (spaces and hyphens replaced with underscores). We use ast.parse
to reject anything that isn't a pure expression and only allow whitelisted operators.
"""
from __future__ import annotations

import ast
import math
import operator
from typing import Any

import numpy as np

_DIST_FN_NAMES = frozenset({"norm", "uniform", "triang", "lognorm", "expon"})

def _safe_log(x: Any) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    if np.any(arr <= 0):
        raise ValueError(
            "log() received zero or negative values. "
            "Ensure the input is strictly positive before taking a logarithm."
        )
    return np.log(arr)


def _safe_log10(x: Any) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    if np.any(arr <= 0):
        raise ValueError(
            "log10() received zero or negative values. "
            "Ensure the input is strictly positive before taking a logarithm."
        )
    return np.log10(arr)


_SAFE_NAMES: dict[str, Any] = {
    "abs": np.abs,
    "sqrt": np.sqrt,
    "log": _safe_log,
    "log10": _safe_log10,
    "exp": np.exp,
    "max": np.maximum,
    "min": np.minimum,
    "clip": np.clip,
    "round": np.round,
    "pi": math.pi,
    "e": math.e,
    "if_else": np.where,
}

_ALLOWED_NODE_TYPES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Call,
    ast.Constant,
    ast.Name,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.USub,
    ast.UAdd,
    ast.IfExp,
    ast.Compare,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.Not,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Load,
    ast.Store,
    ast.Del,
    ast.Tuple,
    ast.List,
)


def _make_dist_fns(rng: np.random.Generator, size: int) -> dict[str, Any]:
    return {
        "norm":    lambda mu=0.0, sigma=1.0:            rng.normal(mu, sigma, size),
        "uniform": lambda low=0.0, high=1.0:            rng.uniform(low, high, size),
        "triang":  lambda low=0.0, mode=0.5, high=1.0: rng.triangular(low, mode, high, size),
        "lognorm": lambda mu=0.0, sigma=1.0:            np.exp(rng.normal(mu, sigma, size)),
        "expon":   lambda scale=1.0:                    rng.exponential(scale, size),
    }


def _check_safe(node: ast.AST) -> None:
    if not isinstance(node, _ALLOWED_NODE_TYPES):
        raise ValueError(f"Forbidden expression type: {type(node).__name__}")
    for child in ast.iter_child_nodes(node):
        _check_safe(child)


def evaluate(
    formula: str,
    variables: dict[str, np.ndarray],
    rng: np.random.Generator | None = None,
    n_iterations: int | None = None,
) -> np.ndarray:
    """Evaluate a formula string with numpy arrays as variables."""
    tree = ast.parse(formula.strip(), mode="eval")
    _check_safe(tree.body)

    env = {**_SAFE_NAMES}
    for name, arr in variables.items():
        safe_name = name.replace(" ", "_").replace("-", "_")
        env[safe_name] = arr

    if rng is not None:
        size = n_iterations or (next(iter(variables.values())).shape[0] if variables else 1)
        env.update(_make_dist_fns(rng, size))

    with np.errstate(divide="raise", invalid="raise"):
        try:
            result = eval(compile(tree, "<formula>", "eval"), {"__builtins__": {}}, env)  # noqa: S307
        except FloatingPointError as exc:
            raise ValueError(
                "Formula produced invalid values (division by zero or invalid arithmetic). "
                "Check for cases where a denominator can be zero."
            ) from exc

    result_arr = np.asarray(result, dtype=float)
    if not np.all(np.isfinite(result_arr)):
        raise ValueError(
            "Formula produced non-finite values (inf or NaN). "
            "Check for division by zero or log of non-positive values."
        )
    return result_arr


def validate_formula(formula: str, variable_names: list[str]) -> list[str]:
    """Return a list of error messages; empty means valid."""
    errors: list[str] = []
    try:
        tree = ast.parse(formula.strip(), mode="eval")
        _check_safe(tree.body)
    except SyntaxError as e:
        errors.append(f"Syntax error: {e}")
    except ValueError as e:
        errors.append(str(e))

    defined = {n.replace(" ", "_").replace("-", "_") for n in variable_names} | set(_SAFE_NAMES) | _DIST_FN_NAMES
    try:
        tree = ast.parse(formula.strip(), mode="eval")
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in defined:
                errors.append(f"Unknown variable: '{node.id}'")
    except Exception:
        pass

    return errors
