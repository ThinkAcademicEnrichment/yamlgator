from __future__ import annotations
import yaml
from collections.abc import Mapping
from dataclasses import dataclass, field

from .syntax import (
    SyntaxIssue,
    SyntaxParser,
    Token,
    ValueRef,
)


@dataclass
class ValidationReport:
    issues: list[SyntaxIssue] = field(default_factory=list)
    tokens: dict[str, list[Token]] = field(default_factory=dict)
    edges: dict[str, set[str]] = field(default_factory=dict)


    @property
    def errors(self) -> list[SyntaxIssue]:
        return [i for i in self.issues if i.severity == "ERROR"]

    def format_trace(self) -> str:
        """Human-readable dump of every non-literal directive found in the tree."""
        lines: list[str] = []
        for path, toks in self.tokens.items():
            directives = [t for t in toks if type(t).__name__ != "LiteralText"]
            if directives:
                lines.append(f"  {path}:")
                for d in directives:
                    lines.append(f"    - {d}")
        return "\n".join(lines) if lines else "  (no directives found)"

def _as_mapping(tree: object) -> Mapping:
    if isinstance(tree, Mapping):
        return tree
    if hasattr(tree, "odict") and isinstance(tree.odict, Mapping):
        return tree.odict
    if hasattr(tree, "items") and callable(tree.items):
        return dict(tree.items())
    loaded = yaml.safe_load(str(tree))
    if isinstance(loaded, Mapping):
        return loaded
    raise TypeError(f"Expected a Mapping/Tree/YAMLator, got {type(tree).__name__}")

def validate_tree(
    tree: Mapping,
    parser: SyntaxParser | None = None,
) -> ValidationReport:
    parser = parser or SyntaxParser()
    report = ValidationReport()
    known_paths: set[str] = set()

    tree = _as_mapping(tree)

    def walk(node: object, path_parts: list[str], in_hidden: bool = False) -> None:
        keychain = "/".join(path_parts)

        if isinstance(node, Mapping):
            for raw_k, v in node.items():
                k = str(raw_k)
                child_parts = path_parts + [k]
                child_path = "/".join(child_parts)
                known_paths.add(child_path)

                hidden_branch = in_hidden or k.startswith("_")

                # Parse key itself
                k_toks, k_issues = parser.parse_line(k, "key", child_path, line_no=1)
                report.tokens[f"{child_path} [key]"] = k_toks
                report.issues.extend(k_issues)

                walk(v, child_parts, in_hidden=hidden_branch)

        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, path_parts + [f"[{idx}]"], in_hidden=in_hidden)

        elif isinstance(node, str):
            all_toks: list[Token] = []
            for line_no, line in enumerate(node.splitlines(), start=1):
                toks, issues = parser.parse_line(line, "value", keychain, line_no=line_no)
                all_toks.extend(toks)
                report.issues.extend(issues)

                # Record static dependency edges (skip hidden macro definitions)
                if not in_hidden:
                    for tok in toks:
                        if isinstance(tok, ValueRef) and "))" not in tok.target:
                            target = tok.target.strip("/")
                            if isinstance(tok.index, str):
                                target = f"{tok.index.strip('/')}/{target}"
                            report.edges.setdefault(keychain, set()).add(target)

            report.tokens[keychain] = all_toks

    walk(tree, [])
    _detect_cycles(report, known_paths)
    return report


def _detect_cycles(report: ValidationReport, known_paths: set[str]) -> None:
    """DFS cycle check over static keychain dependencies."""
    # Map short unqualified keys -> full paths when unambiguous
    short_map: dict[str, list[str]] = {}
    for p in known_paths:
        short_map.setdefault(p.rsplit("/", 1)[-1], []).append(p)

    def resolve(target: str) -> str | None:
        if target in known_paths:
            return target
        matches = short_map.get(target, [])
        return matches[0] if len(matches) == 1 else None

    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    seen_cycles: set[tuple[str, ...]] = set()

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for raw_v in report.edges.get(u, ()):
            v = resolve(raw_v)
            if v is None:
                continue
            if state.get(v, 0) == 1:
                cycle = stack[stack.index(v):] + [v]
                sig = tuple(sorted(cycle[:-1]))
                if sig not in seen_cycles:
                    seen_cycles.add(sig)
                    report.issues.append(
                        SyntaxIssue(
                            severity="ERROR",
                            keychain=v,
                            line_no=0,
                            col=0,
                            message=f"Circular dependency: {' -> '.join(cycle)}",
                        )
                    )
            elif state.get(v, 0) == 0:
                dfs(v)
        stack.pop()
        state[u] = 2

    for node in list(report.edges.keys()):
        if state.get(node, 0) == 0:
            dfs(node)