# `yamlgator` Language Specification

- **Spec Version:** `1.1`
- **Status:** Final
- **Model:** Dynamically scoped, staged Term Rewriting System (TRS) over labeled ordered trees.

---

## 1. Overview & Document Structure

`yamlgator` is a YAML-embedded domain-specific language (DSL) for composing, parameterizing, and validating hierarchical configuration trees. A `yamlgator` document is parsed at two levels:

1. **Structural Level (YAML 1.2):** Defines an ordered labeled tree (`Tree`) of mappings, sequences, and scalars.
2. **Directive Level (Embedded DSL):** String keys and string scalar values (including strings inside sequences) may contain embedded `yamlgator` directives introduced by the sigil `))` or file-embed references.

### 1.1 Document Header (`_yamlgator`)

Every standalone `yamlgator` v1.1-compliant document **MUST** declare its specification version using the reserved root-level key `_yamlgator`.

```yaml
# Minimal compliant form (recommended)
_yamlgator: "1.1"

# Extended form (for optional metadata)
_yamlgator:
  spec: "1.1"

```

**Header Rules:**

* **Root-Only:** `_yamlgator` **MUST** be a direct child of the document root mapping. Nested `_yamlgator` keys do not satisfy this requirement.
* **String Literal:** The version value **MUST** be a quoted string matching `MAJOR.MINOR` (e.g., `"1.1"`). Unquoted floats (e.g., `1.1`) are invalid because YAML parsers collapse versions such as `1.10` into `1.1`.
* **Compatibility Policy:**
* `doc.major != parser.major` $\rightarrow$ **Unsupported** (abort before syntax scanning).
* `doc.minor > parser.minor` $\rightarrow$ **Unsupported** (abort before syntax scanning).
* `doc.minor <= parser.minor` (same major) $\rightarrow$ **Compatible** (e.g., `"1.0"` documents remain valid under a `"1.1"` parser).


* **Runtime Visibility:** Because `_yamlgator` begins with `_`, it is treated as a hidden key and ignored by all runtime transformers and static directive scanners.

### 1.2 Hidden Keys (`_` Prefix)

Any key beginning with `_` (e.g., `_yamlgator`, `_internal`, `_defaults`, `_probe_version`) is a **hidden node** with two distinct properties:

1. **Output & Scan Exclusion:** Its subtree is skipped during static directive scanning and direct transformation, and is excluded from the final output tree.
2. **Call-by-Name (Macro) Evaluation:** When explicitly referenced via a `ValueRef` (e.g., `))_probe_version`), a hidden key's value is substituted **unevaluated** into the caller's scope. Any scope-relative directives inside it (such as `))@[-1]`) bind dynamically to the caller's keychain rather than the macro's defining location.

Non-hidden keys represent **data** and follow call-by-value deferral semantics (see §4.3).

---

## 2. Lexical & Syntactic Grammar (EBNF)

```ebnf
(* ========================================================================= *)
(* 1. Document Header                                                        *)
(* ========================================================================= *)
doc_header      ::= "_yamlgator:" ( spec_version | header_map ) ;
spec_version    ::= '"' digit+ "." digit+ '"' ;
header_map      ::= "{" "spec:" spec_version ( "," meta_entry )* "}" ;

(* ========================================================================= *)
(* 2. Identifiers, Keychains, and Indexing                                   *)
(* ========================================================================= *)
ident           ::= [a-zA-Z0-9_] [a-zA-Z0-9_.-]* ;
keychain        ::= "/"? ident ( "/" ident )* "/"? ;

index_arg       ::= slice_spec | int_lit | keychain ;
slice_spec      ::= int_lit? ":" int_lit? ( ":" non_zero_int )? ;
int_lit         ::= "-"? digit+ ;
non_zero_int    ::= "-"? [1-9] digit* ;

quoted_str      ::= "'" ( "\\" . | [^'\\] )* "'"
                  | '"' ( "\\" . | [^"\\] )* '"' ;

(* ========================================================================= *)
(* 3. Line-Level Token Streams                                               *)
(* ========================================================================= *)
key_line        ::= ( key_directive | literal_text )* ;
value_line      ::= ( value_directive | file_embed | literal_text )* ;

key_directive   ::= import_key
                  | for_key
                  | if_key_expr
                  | value_ref
                  | at_ref
                  | staged_prefix ;

value_directive ::= if_value_expr
                  | bang_call
                  | value_ref
                  | at_ref
                  | staged_prefix ;

(* ========================================================================= *)
(* 4. Value & Context References (ValueTransformer, KeyTransformer)          *)
(* ========================================================================= *)
staged_prefix   ::= "))" ;  (* When immediately followed by another "))" *)

value_ref       ::= "))" "#"? ( braced_target | unbraced_target ) index_suffix? ;
braced_target   ::= "{" braced_body "}" ;
braced_body     ::= ( balanced_chars_or_nested_directives )+ ;
unbraced_target ::= keychain ;
index_suffix    ::= "[" index_arg "]" ;

(* ========================================================================= *)
(* 5. Ancestor / Relative Key References (AtTransformer)                     *)
(* ========================================================================= *)
at_ref          ::= "))" ( "{@" at_offset? "}" | "@" at_offset? ) ;
at_offset       ::= "[" int_lit "]" ;

(* ========================================================================= *)
(* 6. Conditionals (IfTransformer, IfKeyTransformer)                         *)
(* ========================================================================= *)
if_key_expr     ::= "))?{" if_cond "}" "/"? ;
if_value_expr   ::= "))?{" if_cond ":" if_branch ( ":" if_branch )? "}" ;
if_branch       ::= quoted_str | keychain | literal_text ;

if_cond         ::= or_expr ;
or_expr         ::= and_expr ( "|" and_expr )* ;
and_expr        ::= cmp_expr ( "&" cmp_expr )* ;
cmp_expr        ::= unary_expr ( ( "==" | "!=" ) unary_expr )? ;
unary_expr      ::= "!" unary_expr | primary_expr ;
primary_expr    ::= "(" or_expr ")"
                  | quoted_str
                  | cond_ref ;

cond_ref        ::= keychain index_suffix?
                  | staged_ref ;   (* Contains unevaluated "))", e.g. ))@[-1]/debug *)

(* ========================================================================= *)
(* 7. Loops (ForKeyTransformer) — Key Position Only                          *)
(* ========================================================================= *)
for_key         ::= "))${" ident ws+ "in" ws+ ( keychain | staged_ref ) "}" "/"? ;

(* ========================================================================= *)
(* 8. Imports & File Embeds (ImportKey, YAMLTransformer, PlainText)          *)
(* ========================================================================= *)
import_key      ::= "))+" ident ;
file_embed      ::= ( "./" | "/" ) path_chars "#" fragment ;
fragment        ::= ( keychain | staged_ref | "/" ) ;

(* ========================================================================= *)
(* 9. Function Calls (BangTransformer) — Value Position Only                 *)
(* ========================================================================= *)
bang_call       ::= "))!" ident "(" balanced_args? ")" ;

```

---

## 3. Bracing, Unwrapping, and Delimiter Rules

### 3.1 Trailing Slash (`/`) Semantics

A trailing `/` on a keychain reference **unwraps** the target node (returning its value rather than a single-key wrapper mapping) and acts as a terminator for unbraced references:

* **Unbraced (`))a/`):** The trailing `/` is part of the directive and is consumed on substitution. To emit a literal `/` immediately after an unbraced reference, double the slash (`//`):
* `))work-dir//tmpfs` $\rightarrow$ `ValueRef('work-dir/')` + `LiteralText('/tmpfs')` $\rightarrow$ `/mnt/work/tmpfs`.


* **Braced (`)){a/}`):** Everything belonging to the keychain—**including the unwrap `/**`—**MUST** appear inside `{...}`. Any `/` *outside* `}` is strictly literal text:
* `)){a/}` $\rightarrow$ unwraps `a`.
* `)){work-dir}/tmpfs` $\rightarrow$ `ValueRef('work-dir')` + `LiteralText('/tmpfs')` $\rightarrow$ `/mnt/work/tmpfs`.
* `)){a}/` $\rightarrow$ `ValueRef('a')` + `LiteralText('/')` (does **not** unwrap `a`).


* **Block Modifiers (`))?{cond}/`, `))${v in xs}/`):** In key position, a trailing `/` immediately after `}` strips the conditional or loop wrapper key and merges its children into the parent mapping.

### 3.2 Stringification (`#`)

Prefixing a `ValueRef` target with `#` (`))#a`, `))#a/`, `))#{a/b}`) serializes the resolved YAML subtree or sequence to a string rather than splicing it structurally into the tree.

### 3.3 Indexing & Context Scoping (`[...]`)

A `ValueRef` or `CondRef` may carry a single bracketed suffix `[index_arg]`:

* **Integer (`[0]`, `[-1]`):** Indexes into a resolved sequence or string.
* **Slice (`[1:3]`, `[:-1]`):** Slices a resolved sequence or string. A step of `0` (`[::0]`) is a syntax error.
* **Context Keychain (`[xtoo-build-data]`):** Scopes the lookup of `target` strictly within the subtree rooted at `context`.

---

## 4. Operational Semantics

### 4.1 Fixed-Point Rewriting

`yamlgator` evaluates a document by repeatedly applying its registered transformer pipeline (`TransformerObject.evaluate()`) until a full pass produces no changes (fixed point).

### 4.2 Innermost-First (Applicative-Order) Reduction

To guarantee deterministic evaluation of staged and nested expressions independent of transformer pass order:

1. **Staged Prefix (`))))...`):** Each leading `))` immediately preceding another `))` is emitted as a `StagedPrefix` literal on the current pass and becomes active on the subsequent pass.
2. **Braced Nesting (`)){...}`):** A braced `ValueRef` is **only reducible** when its body contains no unevaluated `))` directives. If `))` is present inside `{...}`, the scanner skips the outer `)){` and reduces inner directives first:
```yaml
# Pass 0
cflags: )){)){x-arch}/)){x-specialization}/cflags}[xtoo-build-data]
# Pass 1 (inner directives reduce)
cflags: )){amd64/zen/cflags}[xtoo-build-data]
# Pass 2 (outer braced ref resolves in context)
cflags: -march=znver1 -O2 -pipe

```


3. **Staged Conditionals:** If `if_cond` contains any `CondRef(staged=True)` (e.g., `! ))@[-1]/debug_mode`), `IfTransformer` / `IfKeyTransformer` defers evaluation until the staged reference resolves on an earlier pass.

### 4.3 Call-by-Value Deferral (Cross-Scope Hygiene)

To prevent dynamic variable capture when a non-hidden key references another non-hidden key whose value has not finished reducing in its own scope:

1. **Trigger:** When `ValueTransformer` resolves a `ValueRef` whose target leaf key does **not** begin with `_`, it inspects the looked-up value for any remaining unevaluated `))` directives.
2. **Deferral:** If an unevaluated `))` directive is present, `ValueTransformer` **MUST** leave the token unchanged and defer substitution to a subsequent fixed-point pass, allowing the target to finish reducing in its own defining scope first.
3. **Container Recursion:** For non-scalar targets, the unevaluated-directive check recurses through:
* **Strings:** Contains `))`.
* **Sequences / Lists:** Any element contains an unevaluated directive.
* **Mappings / `Tree`s:** Any non-hidden key or its associated value contains an unevaluated directive. Nested `_`-prefixed hidden keys inside the mapping are **skipped**, as their directives are intentionally deferred macros.


4. **Macro Exception:** Targets whose leaf key begins with `_` bypass deferral and substitute immediately (call-by-name), preserving caller-scope binding for `))@[-n]`.
5. **Termination Guarantee:** If a deferred non-hidden target can never finish reducing (e.g., due to a missing key), deferral does not cause non-termination; once no other node mutates, the fixed-point loop terminates cleanly and leaves the dependent directive unresolved.

### 4.4 Conditional Evaluation (`if_cond`)

* **Precedence (lowest to highest):** `|` (short-circuit OR) $<$ `&` (short-circuit AND) $<$ `==`, `!=` $<$ `!` (unary NOT) $<$ `(...)`.
* **Boolean Coercion:** YAML booleans and case-variants of `y`/`yes`/`true`/`on` evaluate to `True`; `n`/`no`/`false`/`off` evaluate to `False`.
* **Branch Resolution:** Quoted branch strings (`'https://mcshell.org:443'`) are unquoted and returned verbatim. Unquoted branches attempt a keychain lookup first and fall back to the literal token if not found.

---

## 5. Multi-Phase Validation Model

Pre-flight validation (`YAMLator.validate(context_tree=None, check_version=True)`) executes in three deterministic phases without mutating the tree:

| Phase | Owner | Responsibility |
| --- | --- | --- |
| **Phase 0: Version Check** | `VersionValidator` *(always-on)* | Verifies the root `_yamlgator` header exists, is a quoted `MAJOR.MINOR` string, and is compatible with `SPEC_VERSION`. Aborts immediately on `UNSUPPORTED_SPEC_VERSION`. |
| **Phase 1: Single-Pass Syntax Scan** | `scan_tree()` + `SyntaxParser` | Walks the tree once via `Tree.visit(pre_process, post_process, value_process)`, building a `ScanResult` of typed AST tokens, active `ForKey` loop scopes, and all `SYNTAX_ERROR`s (unclosed delimiters, invalid slices, misplaced key/value directives, malformed `if_cond`). |
| **Phase 2: Modular Semantic Validation** | Registered `AbstractValidator` utilities | Reuses the single `ScanResult` (`include_syntax=False`) to run domain-specific checks without re-parsing the tree. |

### 5.1 Built-In Semantic Checks

* **`ValueValidator`:**
* **Circular Dependencies (`CIRCULAR_DEPENDENCY`):** Exact 3-color DFS over static `ValueRef` edges (both key and value positions).
* **Undefined Variables (`UNDEFINED_VARIABLE`):** Verifies static `ValueRef` targets (and `ForKey` iterables) exist in `self` or `context_tree`, respecting `ForKey` loop-bound variables tracked via `pre_process`/`post_process`.
* **Ambiguous Expressions (`AMBIGUOUS_EXPRESSION`):** Flags unbraced `))path/` immediately adjacent to another directive (e.g., `))config/pkg/))@[-1]`) that should be wrapped in `)){...}`.


* **`PathValidator`:**
* **Missing Files (`MISSING_FILE`):** Verifies static `FileEmbed` paths exist on disk relative to the document base directory.
* **Missing Selectors (`MISSING_SELECTOR`):** For embedded `.yaml`/`.yml` files with static selector fragments, loads and caches the target `Tree` and verifies the selector keychain exists.



---

## 6. Revision History

* **1.1:** Formalized hidden keys (`_`) as call-by-name macros (§1.2) and added call-by-value deferral (§4.3) for non-hidden targets—including recursive key/value inspection on sequences and mappings—to prevent cross-scope dynamic variable capture.
* **1.0:** Initial finalized specification: `_yamlgator` header, EBNF grammar (including `if_cond`), braced trailing-slash rules, innermost-first reduction, and three-phase validation.

