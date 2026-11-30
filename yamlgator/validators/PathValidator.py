from __future__ import annotations

from yamlgator.constants import yaml, YAML_EXTENSIONS, RESERVED_FRAGMENTS
from pathlib import Path

from ..constants import KEY_OR_KEYCHAIN_OP, ic
from ..lang.syntax import FileEmbed
from ..tree import Tree
from .AbstractValidator import AbstractValidator, ScanResult
from .issues import ValidationIssue, ValidationResult


class PathValidator(AbstractValidator):
    """Validates that all static FileEmbed references exist on disk."""

    def __init__(self, *args, base_dir: Path | str | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.base_dir = Path(base_dir) if base_dir is not None else None

    def validate(
        self,
        context_tree: Tree | None = None,
        scan: ScanResult | None = None,
        include_syntax: bool = True,
    ) -> list[ValidationResult]:
        scan = scan or self._scan_tokens()

        issues: list[ValidationResult] = []
        if include_syntax:
            issues.extend(self._syntax_results(scan))

        issues.extend(self._find_embedded_paths(scan))
        return issues

    def _resolve_base_dir(self) -> Path:
        if self.base_dir is not None:
            return self.base_dir
        # If YAMLator/Tree tracks the loaded file path, resolve relative to it
        for attr in ("root_dir","source_path", "file_path", "path"):
            src = getattr(self, attr, None)
            if src:
                p = Path(src)
                return p.parent if p.is_file() else p
        return Path.cwd()

    def _find_embedded_paths(
        self, scan: ScanResult | None = None
    ) -> list[ValidationResult]:
        scan = scan or self._scan_tokens()
        base = self._resolve_base_dir()
        issues: list[ValidationResult] = []
        tree_cache: dict[Path, Tree | None] = {}

        for keychain, toks in scan.tokens_by_path.items():
            for tok in toks:
                if not isinstance(tok, FileEmbed):
                    continue
                # Skip paths that still depend on unresolved '))' substitutions
                if KEY_OR_KEYCHAIN_OP in tok.path:
                    continue

                raw_path = Path(tok.path).expanduser()
                resolved = raw_path if raw_path.is_absolute() else (base / raw_path).resolve()

                if not resolved.is_file():
                    issues.append(
                        ValidationResult(
                            issue_type=ValidationIssue.MISSING_FILE,
                            message=ValidationIssue.MISSING_FILE.value.format(
                                path=tok.path,
                                resolved=resolved,
                            ),
                            keychain=keychain,
                        )
                    )
                    continue

                # Only inspect selector fragments on YAML files with static fragments
                fragment = str(tok.fragment) if tok.fragment else ""
                if (
                    not fragment
                    or fragment in RESERVED_FRAGMENTS
                    or KEY_OR_KEYCHAIN_OP in fragment
                    or resolved.suffix.lower() not in YAML_EXTENSIONS
                ):
                    continue

                if resolved not in tree_cache:
                    try:
                        with resolved.open("r") as _f:
                            tree_cache[resolved] = Tree.load(_f)
                    except (yaml.YAMLError, OSError, TypeError):
                        tree_cache[resolved] = None

                resolved_tree = tree_cache[resolved]
                if resolved_tree is None:
                    continue

                try:
                    resolved_tree.get(fragment)
                except KeyError:
                    issues.append(
                        ValidationResult(
                            issue_type=ValidationIssue.MISSING_SELECTOR,
                            message=ValidationIssue.MISSING_SELECTOR.value.format(
                                path=tok.path,
                                fragment=tok.fragment,
                            ),
                            keychain=keychain,
                        )
                    )

        return issues