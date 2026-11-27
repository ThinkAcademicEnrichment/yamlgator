from __future__ import annotations

from ..constants import *
from ..lang.syntax import IfExpr, ForKey, ValueRef, AtRef, BangCall, ValueRef
from ..tree import *
from .AbstractValidator import AbstractValidator, ScanResult
from .issues import ValidationIssue, ValidationResult

class _DEBUG:
    ValueValidator = True


class ValueValidator(AbstractValidator):
    """
    Validates a tree for syntax errors, circular dependencies, and undefined
    variables before the main transformation process is run.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def validate(self, context_tree: AbstractValidator | None = None, scan: ScanResult | None = None, include_syntax: bool = True, ) -> list[ValidationResult]:
        """Runs syntax, cycle, and undefined-variable validation in a single tree scan."""

        ctx = context_tree if context_tree is not None else self.context_tree
        scan = scan or self._scan_tokens()

        issues: list[ValidationResult] = []
        # 1. Syntax errors from SyntaxParser
        for err in scan.syntax_issues:
            issues.append(
                ValidationResult(
                    issue_type=ValidationIssue.SYNTAX_ERROR,
                    message=ValidationIssue.SYNTAX_ERROR.value.format(
                        location=f"{err.keychain}:{err.line_no}:{err.col}",
                        detail=err.message,
                    ),
                    keychain=err.keychain,
                    line_no=err.line_no,
                    col=err.col,
                )
            )

        # 2. Static circular dependency detection (3-color DFS)
        issues.extend(self._find_circular_dependencies(scan))

        # 3. Undefined variable detection (respecting ForKey loop scopes & context_tree)
        issues.extend(self._find_undefined_variables(ctx, scan))

        # 4. Ambigous keys
        issues.extend(self._find_ambiguous_expressions(scan))

        return issues

    def _find_circular_dependencies(
        self, scan: ScanResult | None = None
    ) -> list[ValidationResult]:
        """Detects cyclical dependencies using 3-color DFS over static references."""
        scan = scan or self._scan_tokens()

        known_set = set(scan.known_paths)
        short_map: dict[str, list[str]] = {}
        for p in scan.known_paths:
            short_map.setdefault(p.rsplit("/", 1)[-1], []).append(p)

        def resolve(target: str) -> str | None:
            if target in known_set:
                return target
            matches = short_map.get(target)
            return matches[0] if matches else None

        # Build adjacency list from both value-position and key-position ValueRefs
        edges: dict[str, list[str]] = {}
        for token_map in (scan.tokens_by_path, scan.key_tokens_by_path):
            for path, toks in token_map.items():
                bound = scan.bound_vars_by_path.get(path, set())
                for tok in toks:
                    if not isinstance(tok, ValueRef):
                        continue
                    target = self._static_ref_target(tok)
                    if not target or target.split("/", 1)[0] in bound:
                        continue
                    resolved = resolve(target)
                    if resolved is None or resolved == path:
                        continue
                    adj = edges.setdefault(path, [])
                    if resolved not in adj:
                        adj.append(resolved)

        # 0 = unvisited, 1 = visiting (on current recursion stack), 2 = visited
        color: dict[str, int] = {}
        stack: list[str] = []
        seen_cycles: set[tuple[str, ...]] = set()
        issues: list[ValidationResult] = []

        def dfs(u: str) -> None:
            color[u] = 1
            stack.append(u)
            for v in edges.get(u, ()):
                state = color.get(v, 0)
                if state == 1:
                    cycle = stack[stack.index(v):]
                    sig = tuple(sorted(cycle))
                    if sig not in seen_cycles:
                        seen_cycles.add(sig)
                        issues.append(
                            ValidationResult(
                                issue_type=ValidationIssue.CIRCULAR_DEPENDENCY,
                                message=ValidationIssue.CIRCULAR_DEPENDENCY.value.format(
                                    path=" -> ".join(cycle)
                                ),
                                keychain=v,
                            )
                        )
                elif state == 0:
                    dfs(v)
            stack.pop()
            color[u] = 2

        for node in list(edges.keys()):
            if color.get(node, 0) == 0:
                dfs(node)

        return issues

    def _find_undefined_variables(
        self,
        context_tree: AbstractValidator | None = None,
        scan: ScanResult | None = None,
    ) -> list[ValidationResult]:
        """Finds static references (and ForKey iterables) not defined in self or context_tree."""
        scan = scan or self._scan_tokens()
        issues: list[ValidationResult] = []
        reported: set[str] = set()

        def check_target(target: str, source_path: str, bound: set[str]) -> None:
            if not target or target == "/" or target in reported:
                return
            if target.split("/", 1)[0] in bound:
                return

            defined = False
            for tree in (self, context_tree):
                if tree is None:
                    continue
                try:
                    tree.get(target)
                    defined = True
                    break
                except KeyError:
                    pass

            if not defined:
                reported.add(target)
                display = self._format_ref_token(target)
                issues.append(
                    ValidationResult(
                        issue_type=ValidationIssue.UNDEFINED_VARIABLE,
                        message=ValidationIssue.UNDEFINED_VARIABLE.value.format(
                            variable=display
                        ),
                        keychain=source_path,
                    )
                )

        # Check value-position references
        for path, toks in scan.tokens_by_path.items():
            bound = scan.bound_vars_by_path.get(path, set())
            for tok in toks:
                if isinstance(tok, ValueRef):
                    target = self._static_ref_target(tok)
                    if target:
                        check_target(target, path, bound)

        # Check key-position references and ))${var in iterable} targets
        for path, toks in scan.key_tokens_by_path.items():
            bound = scan.bound_vars_by_path.get(path, set())
            for tok in toks:
                if isinstance(tok, ValueRef):
                    target = self._static_ref_target(tok)
                    if target:
                        check_target(target, path, bound)
                # TODO: move this to a dedicated ForKeyTransformer validator
                elif isinstance(tok, ForKey) and KEY_OR_KEYCHAIN_OP not in tok.iterable:
                    check_target(tok.iterable.strip("/"), path, bound)

        return issues

    def _find_ambiguous_expressions(
        self, scan: ScanResult | None = None
    ) -> list[ValidationResult]:
        """Flag unbraced '))path/' immediately followed by another directive."""
        scan = scan or self._scan_tokens()
        issues: list[ValidationResult] = []
        directive_types = (AtRef, ValueRef, IfExpr, BangCall)

        for token_map in (scan.tokens_by_path, scan.key_tokens_by_path):
            for path, toks in token_map.items():
                for left, right in zip(toks, toks[1:]):
                    if (
                        isinstance(left, ValueRef)
                        and not left.braced
                        and left.trailing_slash
                        and left.index is None
                        and isinstance(right, directive_types)
                    ):
                        issues.append(
                            ValidationResult(
                                issue_type=ValidationIssue.AMBIGUOUS_EXPRESSION,
                                message=ValidationIssue.AMBIGUOUS_EXPRESSION.value.format(
                                    left=f")){left.target}",
                                    right=self._describe_token(right),
                                ),
                                keychain=path,
                            )
                        )
        return issues

    @staticmethod
    def _describe_token(tok) -> str:
        if isinstance(tok, AtRef):
            off = f"[{tok.offset}]" if tok.offset is not None else ""
            return f")){{@ {off}}}".replace(" ", "") if tok.braced else f"))@{off}"
        if isinstance(tok, ValueRef):
            return f")){{{tok.target}}}" if tok.braced else f")){tok.target}"
        if isinstance(tok, BangCall):
            return f"))!{tok.func_name}(...)"
        if isinstance(tok, IfExpr):
            return f"))?{{{tok.condition}...}}"
        return str(tok)