from __future__ import annotations

import re
from collections.abc import Mapping

from ..constants import SPEC_VERSION  # e.g. SPEC_VERSION = "1.0"
from ..tree import Tree
from .issues import ValidationIssue, ValidationResult

HEADER_KEY = "_yamlgator"
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)$")


def _parse_version(raw: str) -> tuple[int, int] | None:
    m = _VERSION_RE.match(raw.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def validate_version(
    tree: Tree,
    supported_version: str = SPEC_VERSION,
) -> list[ValidationResult]:
    """Verify the root '_yamlgator' header exists and is compatible with this parser."""
    root = getattr(tree, "odict", tree)
    if not isinstance(root, Mapping) or HEADER_KEY not in root:
        return [
            ValidationResult(
                issue_type=ValidationIssue.MISSING_SPEC_VERSION,
                message=ValidationIssue.MISSING_SPEC_VERSION.value.format(
                    expected=supported_version
                ),
                keychain=HEADER_KEY,
            )
        ]

    header = root[HEADER_KEY]
    if isinstance(header, Mapping):
        if "spec" not in header:
            return [
                ValidationResult(
                    issue_type=ValidationIssue.INVALID_SPEC_VERSION,
                    message=ValidationIssue.INVALID_SPEC_VERSION.value.format(
                        detail="mapping header is missing required 'spec' key",
                        expected=supported_version,
                    ),
                    keychain=f"{HEADER_KEY}/spec",
                )
            ]
        raw_ver = header["spec"]
    else:
        raw_ver = header

    if not isinstance(raw_ver, str):
        return [
            ValidationResult(
                issue_type=ValidationIssue.INVALID_SPEC_VERSION,
                message=ValidationIssue.INVALID_SPEC_VERSION.value.format(
                    detail=f"version must be a quoted string, got {type(raw_ver).__name__} ({raw_ver!r})",
                    expected=supported_version,
                ),
                keychain=HEADER_KEY,
            )
        ]

    doc_ver = _parse_version(raw_ver)
    if doc_ver is None:
        return [
            ValidationResult(
                issue_type=ValidationIssue.INVALID_SPEC_VERSION,
                message=ValidationIssue.INVALID_SPEC_VERSION.value.format(
                    detail=f"malformed version '{raw_ver}'",
                    expected=supported_version,
                ),
                keychain=HEADER_KEY,
            )
        ]

    cur_ver = _parse_version(supported_version)
    assert cur_ver is not None, f"Invalid SPEC_VERSION constant: {supported_version!r}"

    doc_major, doc_minor = doc_ver
    cur_major, cur_minor = cur_ver
    if doc_major != cur_major or doc_minor > cur_minor:
        return [
            ValidationResult(
                issue_type=ValidationIssue.UNSUPPORTED_SPEC_VERSION,
                message=ValidationIssue.UNSUPPORTED_SPEC_VERSION.value.format(
                    found=raw_ver,
                    expected=supported_version,
                ),
                keychain=HEADER_KEY,
            )
        ]

    return []