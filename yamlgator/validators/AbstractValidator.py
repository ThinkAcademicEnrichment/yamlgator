from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from ..constants import (
    KEY_OR_KEYCHAIN_OP,
    KEYCHAIN_LEFT_BOUND,
    KEYCHAIN_RIGHT_BOUND,
)
from ..lang.syntax import ForKey, SyntaxIssue, SyntaxParser, Token, ValueRef
from ..tree import Tree
from .issues import ValidationIssue, ValidationResult

@dataclass
class ScanResult:
    """Single-pass AST scan of a Tree produced by Tree.visit()."""
    tokens_by_path: dict[str, list[Token]] = field(default_factory=dict)
    key_tokens_by_path: dict[str, list[Token]] = field(default_factory=dict)
    bound_vars_by_path: dict[str, set[str]] = field(default_factory=dict)
    known_paths: list[str] = field(default_factory=list)
    syntax_issues: list[SyntaxIssue] = field(default_factory=list)


def scan_tree(tree: Tree, parser: SyntaxParser | None = None) -> ScanResult:
    """Walk any Tree once via Tree.visit(), returning tokens, loop scopes, and syntax issues."""
    parser = parser or SyntaxParser()
    result = ScanResult()
    known_set: set[str] = set()
    # Stack of (branch_keychain_tuple, loop_var_name) for active ))${var in ...} scopes
    loop_scope: list[tuple[tuple[str, ...], str]] = []

    def _record_path(path: str) -> None:
        if path and path not in known_set:
            known_set.add(path)
            result.known_paths.append(path)

    def _active_vars() -> set[str]:
        return {var for _, var in loop_scope}

    def _scan_string(text: str, path: str, out_tokens: list[Token]) -> None:
        for line_no, line in enumerate(text.splitlines(), start=1):
            toks, issues = parser.parse_line(line, "value", path, line_no=line_no)
            out_tokens.extend(toks)
            result.syntax_issues.extend(issues)

    def _scan_nested_mapping(mapping: Mapping, path_parts: list[str]) -> None:
        """Handle mappings nested inside YAML lists (which Tree.visit passes as leaf values)."""
        for raw_k, v in mapping.items():
            k = str(raw_k)
            if k.startswith("_"):
                continue
            child_parts = [*path_parts, k]
            child_path = "/".join(child_parts)
            _record_path(child_path)

            k_toks, k_issues = parser.parse_line(k, "key", child_path, line_no=1)
            result.key_tokens_by_path[child_path] = k_toks
            result.bound_vars_by_path[child_path] = _active_vars()
            result.syntax_issues.extend(k_issues)

            if isinstance(v, Mapping):
                _scan_nested_mapping(v, child_parts)
            elif isinstance(v, (str, list)):
                _val(v, child_parts)

    def _pre(node, keychain):
        if any(str(part).startswith("_") for part in keychain):
            return

        if keychain:
            branch_path = "/".join(str(p) for p in keychain)
            _record_path(branch_path)
            # Push loop variable if this branch was opened by a ))${var in ...} key
            parent_key = str(keychain[-1])
            p_toks, _ = parser.parse_line(parent_key, "key", branch_path, line_no=1)
            for tok in p_toks:
                if isinstance(tok, ForKey):
                    loop_scope.append((tuple(str(p) for p in keychain), tok.var_name))

        # Scan all direct child keys (both branch and leaf keys) in document order
        current_vars = _active_vars()
        for raw_k in node.keys():
            k = str(raw_k)
            if k.startswith("_"):
                continue
            child_path = "/".join([*(str(p) for p in keychain), k])
            _record_path(child_path)
            k_toks, k_issues = parser.parse_line(k, "key", child_path, line_no=1)
            result.key_tokens_by_path[child_path] = k_toks
            result.bound_vars_by_path[child_path] = set(current_vars)
            result.syntax_issues.extend(k_issues)

    def _post(node, keychain):
        if not keychain:
            return
        kc_tuple = tuple(str(p) for p in keychain)
        while loop_scope and loop_scope[-1][0] == kc_tuple:
            loop_scope.pop()

    def _val(value, keychain):
        if any(str(part).startswith("_") for part in keychain):
            return
        if not isinstance(value, (str, list)):
            return

        path = "/".join(str(p) for p in keychain)
        _record_path(path)
        all_toks: list[Token] = []

        if isinstance(value, str):
            _scan_string(value, path, all_toks)
        else:
            for idx, item in enumerate(value):
                if isinstance(item, str):
                    _scan_string(item, path, all_toks)
                elif isinstance(item, Mapping):
                    _scan_nested_mapping(item, [*(str(p) for p in keychain), f"[{idx}]"])

        result.tokens_by_path[path] = all_toks
        result.bound_vars_by_path[path] = _active_vars()

    tree.visit(pre_process=_pre, post_process=_post, value_process=_val)

    return result

def syntax_results(scan: ScanResult) -> list[ValidationResult]:
    """Convert SyntaxIssue records into ValidationResult objects."""
    return [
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
        for err in scan.syntax_issues
    ]

class AbstractValidator(Tree):
    def __init__(self, *args, context_tree: AbstractValidator | None = None, **kwargs):
        self.context_tree = context_tree
        super().__init__(*args, **kwargs)
        self._syntax_parser = SyntaxParser()

    def _syntax_results(self, scan: ScanResult) -> list[ValidationResult]:
        return [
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
            for err in scan.syntax_issues
        ]

    @staticmethod
    def _format_ref_token(target: str) -> str:
        """Format a normalized keychain target back into '))key' or ')){a/b}'."""
        if "/" in target:
            return f"{KEY_OR_KEYCHAIN_OP}{KEYCHAIN_LEFT_BOUND}{target}{KEYCHAIN_RIGHT_BOUND}"
        return f"{KEY_OR_KEYCHAIN_OP}{target}"

    @staticmethod
    def _static_ref_target(tok: ValueRef) -> str | None:
        """Return normalized target keychain for a static ValueRef, or None if staged."""
        if KEY_OR_KEYCHAIN_OP in tok.target:
            return None
        target = tok.target.strip("/")
        if not target:
            return None
        if isinstance(tok.index, str):
            ctx = tok.index.strip("/")
            if ctx:
                return f"{ctx}/{target}"
        return target

    def _scan_tokens(self) -> ScanResult:
        """Walk the tree once via Tree.visit(), collecting tokens, loop scopes, and syntax issues."""
        return scan_tree(self, self._syntax_parser)

    def _syntax_results(self, scan: ScanResult) -> list[ValidationResult]:
        return syntax_results(scan)

    def invert(self):
        """Creates an inverted index mapping each referenced variable to its usage keychains."""
        scan = self._scan_tokens()
        _var_tree = self.__class__()

        for path, toks in scan.tokens_by_path.items():
            bound = scan.bound_vars_by_path.get(path, set())
            for tok in toks:
                if not isinstance(tok, ValueRef):
                    continue
                target = self._static_ref_target(tok)
                if not target or target.split("/", 1)[0] in bound:
                    continue
                token_key = self._format_ref_token(target)
                locs = _var_tree.odict.get(token_key, [])
                locs.append(path)
                _var_tree.odict[token_key] = locs

        return _var_tree

    def reduce(self):
        """Builds a dependency graph mapping each keychain to the variable tokens it depends on."""
        scan = self._scan_tokens()
        _reduced_tree = self.__class__()

        for path, toks in scan.tokens_by_path.items():
            if not path:
                continue
            keychain = path.split("/")
            bound = scan.bound_vars_by_path.get(path, set())
            deps: list[str] = []

            for tok in toks:
                if not isinstance(tok, ValueRef):
                    continue
                target = self._static_ref_target(tok)
                if not target or target.split("/", 1)[0] in bound:
                    continue
                if target != path and target != keychain[-1]:
                    deps.append(self._format_ref_token(target))

            if deps:
                _reduced_tree.get(keychain, deps)

        return _reduced_tree