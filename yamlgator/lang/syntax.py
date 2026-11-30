from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Literal, TypeVar

T = TypeVar("T")
Position = Literal["key", "value"]

# --- Lexical Primitives (aligned with SPEC v1.0) ---

KEY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
KEYCHAIN_RE = re.compile(r"^/?(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*/?$")
UNBRACED_KC_RE = re.compile(r"/?(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*/?")
INT_RE = re.compile(r"^-?\d+$")
SLICE_RE = re.compile(r"^(-?\d*):(-?\d*)(?::(-?\d*))?$")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
FILE_EMBED_RE = re.compile(r"(?:\./|/)[^\0#\s'\"]+#[^\s'\"]*")


# --- AST Nodes & Diagnostics ---

@dataclass(frozen=True)
class SliceSpec:
    start: int | None
    stop: int | None
    step: int | None = None

    def to_slice(self) -> slice:
        return slice(self.start, self.stop, self.step)


@dataclass(frozen=True)
class LiteralText:
    text: str


@dataclass(frozen=True)
class StagedPrefix:
    """Outer '))' waiting for an inner directive to resolve (e.g. '))))b//[a]')."""
    raw: str = "))"


@dataclass(frozen=True)
class ValueRef:
    target: str
    braced: bool
    stringify: bool = False          # '))#'
    trailing_slash: bool = False     # unwrap / delimiter
    index: SliceSpec | int | str | None = None


@dataclass(frozen=True)
class AtRef:
    braced: bool
    offset: int | None = None        # None -> self, negative int -> ancestor


@dataclass(frozen=True)
class CondLiteral:
    value: str                       # unquoted string literal


@dataclass(frozen=True)
class CondRef:
    target: str                      # keychain or staged expression
    index: SliceSpec | int | str | None = None
    staged: bool = False             # True when target contains '))'


@dataclass(frozen=True)
class CondNot:
    operand: CondNode


@dataclass(frozen=True)
class CondCompare:
    op: Literal["==", "!="]
    left: CondNode
    right: CondNode


@dataclass(frozen=True)
class CondBoolOp:
    op: Literal["&", "|"]
    left: CondNode
    right: CondNode


CondNode = CondLiteral | CondRef | CondNot | CondCompare | CondBoolOp


@dataclass(frozen=True)
class IfExpr:
    condition: str                   # raw condition text (back-compat for _extract)
    cond_ast: CondNode | None = None # parsed & validated condition AST
    true_branch: str | None = None   # None for key-position ))?{cond}/?
    false_branch: str | None = None
    strip_wrapper: bool = False      # trailing '/' in key position


@dataclass(frozen=True)
class ForKey:
    var_name: str
    iterable: str
    concat_mode: bool = False        # trailing '/'


@dataclass(frozen=True)
class ImportKey:
    key_name: str


@dataclass(frozen=True)
class BangCall:
    func_name: str
    raw_args: str


@dataclass(frozen=True)
class FileEmbed:
    path: str
    fragment: str                    # "" -> plaintext, non-empty -> yaml


@dataclass(frozen=True)
class CustomDirective:
    sigil: str
    payload: str


@dataclass(frozen=True)
class SyntaxIssue:
    severity: Literal["ERROR", "WARNING"]
    keychain: str
    line_no: int
    col: int
    message: str


Token = (
    LiteralText | StagedPrefix | ValueRef | AtRef | IfExpr
    | ForKey | ImportKey | BangCall | FileEmbed | CustomDirective
)


# --- Low-Level Quote/Delimiter Helpers ---

def scan_balanced(text: str, start: int, open_ch: str, close_ch: str) -> int | None:
    """Return index of matching close_ch (respecting quotes & nesting), or None."""
    depth = 0
    quote: str | None = None
    i = start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and i + 1 < len(text):
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return None


def split_top_level(text: str, sep: str) -> list[str]:
    """Split text on `sep` only outside quotes, {...}, [...], and (...)."""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    braces = brackets = parens = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(text):
                i += 1
                buf.append(text[i])
            elif ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch == "{":
                braces += 1
                buf.append(ch)
            elif ch == "}":
                braces = max(0, braces - 1)
                buf.append(ch)
            elif ch == "[":
                brackets += 1
                buf.append(ch)
            elif ch == "]":
                brackets = max(0, brackets - 1)
                buf.append(ch)
            elif ch == "(":
                parens += 1
                buf.append(ch)
            elif ch == ")":
                parens = max(0, parens - 1)
                buf.append(ch)
            elif ch == sep and braces == brackets == parens == 0:
                parts.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def parse_index_arg(raw: str) -> SliceSpec | int | str | None:
    """Parse Python slice [a:b:c], integer index [i], or context keychain [ctx]."""
    raw = raw.strip()
    if not raw:
        return None
    if ":" in raw:
        m = SLICE_RE.match(raw)
        if not m:
            return None
        s, e, st = m.groups()
        step = int(st) if st else None
        if step == 0:
            return None
        return SliceSpec(int(s) if s else None, int(e) if e else None, step)
    if INT_RE.match(raw):
        return int(raw)
    if KEYCHAIN_RE.match(raw):
        return raw
    return None

def _tokenize_cond(src: str) -> tuple[list[tuple[str, str]] | None, str | None]:
    """Lex a condition string into (kind, text) pairs."""
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(src)

    while i < n:
        ch = src[i]
        if ch.isspace():
            i += 1
            continue

        # Quoted string literal
        if ch in ("'", '"'):
            quote = ch
            j = i + 1
            chars: list[str] = []
            while j < n:
                c = src[j]
                if c == "\\" and j + 1 < n:
                    chars.append(src[j + 1])
                    j += 2
                    continue
                if c == quote:
                    break
                chars.append(c)
                j += 1
            else:
                return None, "Unclosed string literal in condition."
            tokens.append(("STR", "".join(chars)))
            i = j + 1
            continue

        # Two-char comparison operators
        if src.startswith("==", i) or src.startswith("!=", i):
            tokens.append(("OP", src[i:i + 2]))
            i += 2
            continue

        if ch == "=":
            return None, "Unexpected '=' in condition (did you mean '=='?)."

        # Single-char operators & grouping
        if ch in ("|", "&", "!", "(", ")"):
            tokens.append(("OP", ch))
            i += 1
            continue

        # Keychain ref, indexed ref, or staged directive (e.g. ))@[-1]/debug_mode)
        j = i
        while j < n:
            c = src[j]
            if c.isspace() or c in ("|", "&", "=", "(", ")", "'", '"'):
                break
            if c == "!":
                # Allow '))!' inside a staged directive, otherwise stop
                if j >= 2 and src[j - 2:j] == "))":
                    j += 1
                    continue
                break
            if c in ("[", "{"):
                close_ch = "]" if c == "[" else "}"
                end = scan_balanced(src, j, c, close_ch)
                if end is None:
                    return None, f"Unclosed '{c}' in condition."
                j = end + 1
                continue
            j += 1

        tokens.append(("REF", src[i:j]))
        i = j

    return tokens, None


def _parse_cond_ref(raw: str) -> tuple[CondRef | None, str | None]:
    """Validate and construct a CondRef from a lexed REF token."""
    if "))" in raw:
        return CondRef(target=raw, staged=True), None

    if "[" in raw:
        b_start = raw.index("[")
        if not raw.endswith("]"):
            return None, f"Malformed indexed reference '{raw}' in condition."
        base = raw[:b_start]
        if not KEYCHAIN_RE.match(base):
            return None, f"Invalid keychain '{base}' in condition."
        idx = parse_index_arg(raw[b_start + 1:-1])
        if idx is None:
            return None, f"Invalid slice or context keychain '{raw[b_start:]}' in condition."
        return CondRef(target=base, index=idx), None

    if not KEYCHAIN_RE.match(raw):
        return None, f"Invalid keychain '{raw}' in condition."
    return CondRef(target=raw), None


def parse_condition(src: str) -> tuple[CondNode | None, str | None]:
    """Parse an if_cond string into a CondNode AST, or return (None, error_msg)."""
    tokens, err = _tokenize_cond(src)
    if err or not tokens:
        return None, err or "Empty condition."

    pos = 0

    def peek() -> tuple[str, str] | None:
        return tokens[pos] if pos < len(tokens) else None

    def consume() -> tuple[str, str]:
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        return tok

    def parse_or() -> tuple[CondNode | None, str | None]:
        node, e = parse_and()
        if e:
            return None, e
        while peek() == ("OP", "|"):
            consume()
            rhs, e = parse_and()
            if e:
                return None, e
            node = CondBoolOp("|", node, rhs)  # type: ignore[arg-type]
        return node, None

    def parse_and() -> tuple[CondNode | None, str | None]:
        node, e = parse_cmp()
        if e:
            return None, e
        while peek() == ("OP", "&"):
            consume()
            rhs, e = parse_cmp()
            if e:
                return None, e
            node = CondBoolOp("&", node, rhs)  # type: ignore[arg-type]
        return node, None

    def parse_cmp() -> tuple[CondNode | None, str | None]:
        node, e = parse_unary()
        if e:
            return None, e
        nxt = peek()
        if nxt in (("OP", "=="), ("OP", "!=")):
            _, op = consume()
            rhs, e = parse_unary()
            if e:
                return None, e
            node = CondCompare(op, node, rhs)  # type: ignore[arg-type,assignment]
        return node, None

    def parse_unary() -> tuple[CondNode | None, str | None]:
        if peek() == ("OP", "!"):
            consume()
            operand, e = parse_unary()
            if e:
                return None, e
            return CondNot(operand), None  # type: ignore[arg-type]
        return parse_primary()

    def parse_primary() -> tuple[CondNode | None, str | None]:
        tok = peek()
        if tok is None:
            return None, "Unexpected end of condition."
        kind, text = tok
        if kind == "OP" and text == "(":
            consume()
            node, e = parse_or()
            if e:
                return None, e
            if peek() != ("OP", ")"):
                return None, "Unclosed '(' in condition."
            consume()
            return node, None
        if kind == "STR":
            consume()
            return CondLiteral(text), None
        if kind == "REF":
            consume()
            return _parse_cond_ref(text)
        return None, f"Unexpected token '{text}' in condition."

    ast, err = parse_or()
    if err:
        return None, err
    if pos != len(tokens):
        return None, f"Unexpected trailing token '{tokens[pos][1]}' in condition."
    return ast, None

# --- Modular Extension Registry ---

CustomParser = Callable[[str, int, Position], tuple[CustomDirective, int] | None]


@dataclass
class SyntaxParser:
    """Zero-dependency scanner & syntax validator for yamlgator v1.0."""
    custom_sigils: dict[str, CustomParser] = field(default_factory=dict)

    def register_sigil(self, sigil: str, parser_fn: CustomParser) -> None:
        if len(sigil) != 1 or sigil in ("@", "?", "$", "+", "!", "#", "{"):
            raise ValueError(f"Sigil {sigil!r} is reserved or invalid.")
        self.custom_sigils[sigil] = parser_fn

    def find_first(
        self, line: str, position: Position, expected: type[T]
    ) -> ParsedMatch | None:
        """Scan `line` for the first `expected` directive, returning a (front, match, back) ParsedMatch."""
        n = len(line)
        i = 0
        while i < n:
            if line.startswith("))", i):
                tok, next_i, err = self._parse_directive(line, i, position)
                if err is None and isinstance(tok, expected):
                    # Innermost-first: defer outer ValueRef until nested '))' directives resolve
                    if not (isinstance(tok, ValueRef) and "))" in tok.target):
                        return ParsedMatch(line, (line[:i], line[i:next_i], line[next_i:]))
                i += 1
                continue

            if (
                position == "value"
                and expected is FileEmbed
                and (line.startswith("./", i) or line[i] == "/")
            ):
                prev_ok = i == 0 or line[i - 1].isspace() or line[i - 1] in ("'", '"')
                m = FILE_EMBED_RE.match(line, i) if prev_ok else None
                if m:
                    return ParsedMatch(line, (line[:i], line[i:m.end()], line[m.end():]))

            if line.startswith("))", i):
                tok, next_i, err = self._parse_directive(line, i, position)
                if err is None and isinstance(tok, expected):
                    return ParsedMatch(line, (line[:i], line[i:next_i], line[next_i:]))
                # Advance by 1 so nested or adjacent directives
                # (e.g. ')){))!foo()}' or ')))!foo()') are still found.
                i += 1
                continue

            i += 1
        return None

    def parse_token(
        self, token: str, position: Position, expected: type[T]
    ) -> T | None:
        """Parse a single token and return it if it is a complete match for `expected`."""
        if not token:
            return None

        if token.startswith("))"):
            tok, next_i, err = self._parse_directive(token, 0, position)
            if err is None and next_i == len(token) and isinstance(tok, expected):
                return tok
            return None

        if position == "value" and expected is FileEmbed:
            if FILE_EMBED_RE.fullmatch(token):
                path, frag = token.split("#", 1)
                return FileEmbed(path=path, fragment=frag)  # type: ignore[return-value]

        return None

    def parse_line(
        self, line: str, position: Position, keychain: str = "", line_no: int = 1
    ) -> tuple[list[Token], list[SyntaxIssue]]:
        tokens: list[Token] = []
        issues: list[SyntaxIssue] = []
        i = 0
        n = len(line)
        lit_start = 0

        def flush_literal(end: int) -> None:
            if end > lit_start:
                tokens.append(LiteralText(line[lit_start:end]))

        while i < n:
            # 1. Non-'))' file embed directives (value position only, requires '#')
            if position == "value" and (line.startswith("./", i) or line[i] == "/"):
                prev_ok = i == 0 or line[i - 1].isspace() or line[i - 1] in ("'", '"')
                m = FILE_EMBED_RE.match(line, i) if prev_ok else None
                if m:
                    flush_literal(i)
                    path, frag = m.group(0).split("#", 1)
                    tokens.append(FileEmbed(path=path, fragment=frag))
                    i = lit_start = m.end()
                    continue

            # 2. '))' directives
            if line.startswith("))", i):
                flush_literal(i)
                tok, next_i, err = self._parse_directive(line, i, position)
                if err:
                    issues.append(SyntaxIssue("ERROR", keychain, line_no, i + 1, err))
                    i += 2
                    lit_start = i
                else:
                    if isinstance(tok, ValueRef) and tok.braced and "))" in tok.target:
                        _, inner_issues = self.parse_line(
                            tok.target, "value", keychain=keychain, line_no=line_no
                        )
                        issues.extend(inner_issues)
                    tokens.append(tok)
                    i = lit_start = next_i
                continue

            i += 1

        flush_literal(n)
        return tokens, issues

    def _parse_directive(
        self, line: str, start: int, position: Position
    ) -> tuple[Token | None, int, str | None]:
        pos = start + 2  # past '))'
        if pos >= len(line):
            return None, pos, "Dangling '))' at end of line."

        ch = line[pos]

        # Staged/nested '))' (e.g., '))))b//[a]' or '))))@/')
        if line.startswith("))", pos):
            return StagedPrefix(), pos, None

        # Custom registered sigils
        if ch in self.custom_sigils:
            res = self.custom_sigils[ch](line, pos, position)
            if res is None:
                return None, pos + 1, f"Malformed custom directive ')){ch}'."
            return res[0], res[1], None

        # 1. Import key: ))+<key>
        if ch == "+":
            if position != "key":
                return None, pos + 1, "Import directive '))+' is only valid in key position."
            m = KEY_RE.match(line, pos + 1)
            if not m:
                return None, pos + 1, "Expected key name after '))+'."
            return ImportKey(m.group(0)), m.end(), None

        # 2. For key: ))${var in iterable}/?
        if ch == "$":
            if position != "key":
                return None, pos + 1, "Loop directive '))$' is only valid in key position."
            if pos + 1 >= len(line) or line[pos + 1] != "{":
                return None, pos + 1, "Expected '{' after '))$'."
            end = scan_balanced(line, pos + 1, "{", "}")
            if end is None:
                return None, pos + 2, "Unclosed '{' in '))${...}'."
            body = line[pos + 2:end].strip()
            parts = body.split(" in ", 1)
            if len(parts) != 2 or not KEY_RE.fullmatch(parts[0].strip()):
                return None, end + 1, f"Invalid loop header '{body}'; expected '<var> in <iterable>'."
            next_i = end + 1
            concat = next_i < len(line) and line[next_i] == "/"
            if concat:
                next_i += 1
            return ForKey(parts[0].strip(), parts[1].strip(), concat), next_i, None

        # 3. Conditionals: ))?{...}
        if ch == "?":
            if pos + 1 >= len(line) or line[pos + 1] != "{":
                return None, pos + 1, "Expected '{' after '))?'."
            end = scan_balanced(line, pos + 1, "{", "}")
            if end is None:
                return None, pos + 2, "Unclosed '{' in '))?{...}'."
            body = line[pos + 2:end].strip()
            next_i = end + 1
            if position == "key":
                strip = next_i < len(line) and line[next_i] == "/"
                if strip:
                    next_i += 1
                cond_ast, err = parse_condition(body)
                if err:
                    return None, next_i, err
                return IfExpr(condition=body, cond_ast=cond_ast, strip_wrapper=strip), next_i, None
            else:
                parts = split_top_level(body, ":")
                if len(parts) < 2 or len(parts) > 3:
                    return None, next_i, "Value conditional requires '))?{cond :true [:false]}'."
                cond = parts[0].strip()
                t_val = parts[1].strip()
                f_val = parts[2].strip() if len(parts) == 3 else None
                cond_ast, err = parse_condition(cond)
                if err:
                    return None, next_i, err
                return IfExpr(cond, cond_ast, t_val, f_val), next_i, None

        # 4. Bang call: ))!func(args)
        if ch == "!":
            if position != "value":
                return None, pos + 1, "Bang directive '))!' is only valid in value position."
            m = IDENT_RE.match(line, pos + 1)
            if not m or m.end() >= len(line) or line[m.end()] != "(":
                return None, pos + 1, "Expected 'func(...)' after '))!'."
            end = scan_balanced(line, m.end(), "(", ")")
            if end is None:
                return None, m.end() + 1, f"Unclosed '(' in '))!{m.group(0)}(...'."
            return BangCall(m.group(0), line[m.end() + 1:end]), end + 1, None

        # 5. Unbraced AtRef: ))@ or ))@[-n]
        if ch == "@":
            return self._parse_at_ref(line, pos, braced=False)

        # 6. Braced AtRef or ValueRef: )){...} or ))#{...}
        stringify = False
        if ch == "#":
            stringify = True
            pos += 1
            if pos >= len(line):
                return None, pos, "Expected target after '))#'."
            ch = line[pos]

        if ch == "{":
            if not stringify and line.startswith("{@", pos):
                return self._parse_at_ref(line, pos, braced=True)
            end = scan_balanced(line, pos, "{", "}")
            if end is None:
                return None, pos + 1, "Unclosed '{' in directive."
            inner = line[pos + 1:end]
            if not inner:
                return None, end + 1, "Empty braced reference ')){}}'."
            trailing = inner.endswith("/")
            idx, next_i, err = self._parse_optional_bracket(line, end + 1)
            if err:
                return None, next_i, err
            return ValueRef(inner, True, stringify, trailing, idx), next_i, None

        # 7. Unbraced ValueRef: ))key or ))path/to/key/
        m = UNBRACED_KC_RE.match(line, pos)
        if not m:
            return None, pos + 1, f"Unexpected token after '))': {line[pos:pos+10]!r}."
        raw_kc = m.group(0)
        trailing = raw_kc.endswith("/")
        idx, next_i, err = self._parse_optional_bracket(line, m.end())
        if err:
            return None, next_i, err
        return ValueRef(raw_kc, False, stringify, trailing, idx), next_i, None

    def _parse_at_ref(
        self, line: str, pos: int, braced: bool
    ) -> tuple[AtRef | None, int, str | None]:
        if braced:
            end = scan_balanced(line, pos, "{", "}")
            if end is None:
                return None, pos + 1, "Unclosed '{' in ')){@...}'."
            inner = line[pos + 1:end]  # starts with '@'
            next_i = end + 1
        else:
            # '@[-n]' or '@'
            next_i = pos + 1
            if next_i < len(line) and line[next_i] == "[":
                b_end = scan_balanced(line, next_i, "[", "]")
                if b_end is None:
                    return None, next_i + 1, "Unclosed '[' in '))@[...]'."
                inner = line[pos:b_end + 1]
                next_i = b_end + 1
            else:
                inner = "@"

        if inner == "@":
            return AtRef(braced=braced, offset=None), next_i, None
        if inner.startswith("@[") and inner.endswith("]"):
            raw_off = inner[2:-1].strip()
            if not INT_RE.match(raw_off) or int(raw_off) > 0:
                return None, next_i, f"Positional index must be <= 0, got '{raw_off}'."
            return AtRef(braced=braced, offset=int(raw_off)), next_i, None
        return None, next_i, f"Invalid positional reference '{inner}'."

    def _parse_optional_bracket(
        self, line: str, pos: int
    ) -> tuple[SliceSpec | int | str | None, int, str | None]:
        if pos >= len(line) or line[pos] != "[":
            return None, pos, None
        end = scan_balanced(line, pos, "[", "]")
        if end is None:
            return None, pos + 1, "Unclosed '[' in index/slice suffix."
        raw = line[pos + 1:end]
        parsed = parse_index_arg(raw)
        if parsed is None:
            return None, end + 1, f"Invalid slice or context keychain '[{raw}]'."
        return parsed, end + 1, None



@dataclass(frozen=True)
class ParsedMatch:
    """re.Match-compatible adapter so Transformer._extract() callers work unchanged."""
    raw: str
    _groups: tuple[str | None, ...]

    def groups(self) -> tuple[str | None, ...]:
        return self._groups

    def group(self, idx: int = 0) -> str | None:
        return self.raw if idx == 0 else self._groups[idx - 1]