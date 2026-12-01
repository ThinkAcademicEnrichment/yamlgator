from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..constants import FALSE_VALUES, TRUE_VALUES
from .syntax import (
    CondBoolOp,
    CondCompare,
    CondLiteral,
    CondNode,
    CondNot,
    CondRef,
    SliceSpec,
)

RefResolver = Callable[[str, str | None, Any], Any]

def has_staged_ref(node: CondNode) -> bool:
    """Return True if any leaf in the condition AST still contains an unevaluated '))'."""
    if isinstance(node, CondRef):
        return node.staged
    if isinstance(node, CondNot):
        return has_staged_ref(node.operand)
    if isinstance(node, (CondCompare, CondBoolOp)):
        return has_staged_ref(node.left) or has_staged_ref(node.right)
    return False


def to_bool(val: Any) -> bool:
    """Coerce YAML scalars and yamlgator boolean strings (y/n/yes/no/on/off/true/false)."""
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        stripped = val.strip()
        if stripped in TRUE_VALUES:
            return True
        if stripped in FALSE_VALUES:
            return False
        return bool(stripped)
    return bool(val)


def _eval_value(
    node: CondNode,
    resolve_ref: RefResolver,
    context_tree: Any = None,
) -> Any:
    """Evaluate a node to its underlying value (used for == / != operands and truthiness)."""
    if isinstance(node, CondLiteral):
        return node.value

    if isinstance(node, CondRef):
        key_ctx = node.index if isinstance(node.index, str) else None
        val = resolve_ref(node.target, key_ctx, context_tree)
        if isinstance(node.index, SliceSpec):
            val = val[node.index.to_slice()]
        elif isinstance(node.index, int):
            val = val[node.index]
        return val

    if isinstance(node, CondNot):
        return not to_bool(_eval_value(node.operand, resolve_ref, context_tree))

    # Nested boolean/comparison expressions (e.g., parenthesized sub-expressions)
    return eval_condition(node, resolve_ref, context_tree)


def eval_condition(
    node: CondNode,
    resolve_ref: RefResolver,
    context_tree: Any = None,
) -> bool:
    """Evaluate a parsed CondNode AST to a Python bool."""
    if isinstance(node, CondBoolOp):
        left = eval_condition(node.left, resolve_ref, context_tree)
        if node.op == "&":
            return left and eval_condition(node.right, resolve_ref, context_tree)
        return left or eval_condition(node.right, resolve_ref, context_tree)

    if isinstance(node, CondNot):
        return not eval_condition(node.operand, resolve_ref, context_tree)

    if isinstance(node, CondCompare):
        lhs = _eval_value(node.left, resolve_ref, context_tree)
        rhs = _eval_value(node.right, resolve_ref, context_tree)
        # Normalize string comparisons if YAML parsed one side as int/bool
        if isinstance(lhs, str) != isinstance(rhs, str):
            lhs, rhs = str(lhs), str(rhs)
        return (lhs == rhs) if node.op == "==" else (lhs != rhs)

    # Bare CondRef or CondLiteral -> truthiness check
    return to_bool(_eval_value(node, resolve_ref, context_tree))