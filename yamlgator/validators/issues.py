from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..constants import *


class ValidationIssue(Enum):
    """Enumeration for all possible validation issues."""
    SYNTAX_ERROR = "Syntax error at {location}: {detail}"
    CIRCULAR_DEPENDENCY = "Circular dependency found: {path}"
    UNDEFINED_VARIABLE = "Warning: Undefined variable '{variable}' is found."
    UNUSED_VARIABLE = "Warning: Unused variable '{variable}' is defined but never used."
    AMBIGUOUS_EXPRESSION = (
        "Warning: Unbraced directive '{left}' immediately followed by '{right}' "
        "is pass-order dependent; wrap in ')){{...}}' to disambiguate."
    )
    MISSING_FILE = "Missing embedded file '{path}' (resolved to '{resolved}')."
    MISSING_SELECTOR = "Referenced document {path} is missing {fragment} key."

@dataclass
class ValidationResult:
    """Represents a single validation issue found in a tree."""
    issue_type: ValidationIssue
    message: str
    keychain: str | None = None
    line_no: int | None = None
    col: int | None = None

    def __str__(self) -> str:
        """Returns the human-readable message for this validation issue."""
        return self.message