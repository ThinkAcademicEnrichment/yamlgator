# yamlgator Language Specification

**Version:** 1.0-draft  
**Status:** Draft  
**Host Format:** YAML 1.2 (loaded as ordered `Tree` / `YAMLator` nodes)

---

## 1. Overview & Design Principles

`yamlgator` is a minimal, YAML-embedded **Term Rewriting System (TRS)** evaluated to a **fixed point**. Programs are valid YAML documents whose mapping keys and string scalars contain embedded directives.

### 1.1 Normative Keywords
The keywords **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are to be interpreted as described in RFC 2119.

### 1.2 Architecture Invariant
Evaluation is defined over an ordered pipeline of independent transformers $\mathcal{P} = [T_1, T_2, \dots, T_n]$. Each transformer implements:

    TransformerObject(doc: Tree | YAMLator).evaluate()

mutating `doc` in place. The language is modular: new transformers MAY be registered without altering the core evaluation loop, provided they satisfy the Transformer Contract (§4).

---

## 2. Data Model

1. **Document Tree:** A document $D$ is an ordered tree of YAML mappings (`Tree` / `OrderedDict`), sequences (`list`), and scalars (`str`, `int`, `float`, `bool`, `None`, `bytes`).
2. **Keychain:** Every node in $D$ is addressed by a slash-delimited path of mapping keys from the document root, e.g. `xtoo-build-data/amd64/zen/cflags`.
3. **Hidden Nodes:** Any mapping key prefixed with `_` (e.g., `_project-name-template`) is a **hidden node**.
   - Transformers MUST NOT evaluate directives inside a hidden node's subtree in place.
   - Other nodes MAY reference a hidden node via `))` directives; its raw content is substituted and evaluated at the call site (call-by-name / dynamic macro expansion).
4. **Structural Equality:** Two trees $D_a == D_b$ are equal iff they have identical structure, key order, and scalar values.
5. **Boolean Coercion:** In conditional contexts (`))?`), strings matching `TRUE_VALUES` (`y/yes/true/on`, case variants) evaluate to `True`; strings matching `FALSE_VALUES` (`n/no/false/off`, case variants) evaluate to `False`.

---

## 3. Concrete Syntax (EBNF)

Stage 0 parses the input as standard YAML. Stage 1 parses every non-hidden string scalar and mapping key according to the following grammar.

### 3.1 Lexical Primitives

```ebnf
key_start       ::= [A-Za-z0-9_] ;
key_char        ::= [A-Za-z0-9_.-] ;
key             ::= key_start key_char* ;
keychain        ::= "/"? key ( "/" key )* "/"? ;

int             ::= "-"? [0-9]+ ;
py_slice        ::= int? ":" int? ( ":" int? )? ;
index_arg       ::= py_slice | int | keychain ;

posix_rel       ::= "./" ( [^\0/] | "/" )+ ;     (* MUST NOT end with '#' *)

```

### 3.2 Embedded Line Expressions

```ebnf
line_expr       ::= ( literal_chunk | directive )* ;

directive       ::= value_ref
                  | at_ref
                  | if_expr
                  | import_key
                  | bang_call
                  | file_embed
                  | ext_directive ;

(* Core Reference — ValueTransformer & KeyTransformer *)
value_ref       ::= "))" "#"? ( braced_target | unbraced_target ) bracket_suffix? ;
braced_target   ::= "{" [^}]+ "}" "/"? ;
unbraced_target ::= keychain ;
bracket_suffix  ::= "[" index_arg "]" ;

(* Positional Reference — AtTransformer *)
at_ref          ::= "))" ( "@" bracket_suffix? | "{" "@" bracket_suffix? "}" ) ;

(* Conditionals — IfTransformer & IfKeyTransformer *)
if_expr         ::= "))?{" if_cond ( ":" if_branch )? ( ":" if_branch )? "}" "/"? ;
if_cond         ::= or_expr ;
or_expr         ::= and_expr ( "|" and_expr )* ;
and_expr        ::= cmp_expr ( "&" cmp_expr )* ;
cmp_expr        ::= unary_expr ( ( "==" | "!=" ) unary_expr )? ;
unary_expr      ::= "!" unary_expr | primary_expr ;
primary_expr    ::= "(" or_expr ")"
                  | quoted_str
                  | cond_ref ;

cond_ref        ::= keychain ( "[" index_arg "]" )?
                  | staged_ref ;   (* contains unevaluated '))', e.g. ))@[-1]/debug_mode *)

(* File Merging & Embedding *)
import_key      ::= "))+" key ;                  (* mapping key position only *)
file_embed      ::= posix_rel "#" keychain? ;    (* scalar or list item only *)

(* Python Execution — BangTransformer *)
bang_call       ::= "))!" py_ident "(" arg_list? ")" ;

(* Custom / Modular Extension Point (e.g., plumbum shell pass) *)
ext_directive   ::= "))" ext_sigil ext_payload ;

```

### 3.3 Delimiter & Escaping Rules

* Unbraced tokens (`))key`) terminate at the first character outside `key_char` (e.g., `!`, whitespace, `:`) or at an explicit separator escape:
* `//` consumes one `/` as the token boundary and leaves one `/` in the surrounding text.
* `/-` consumes `/` as the token boundary and leaves `-` in the surrounding text.


* Braced tokens (`)){keychain}`) terminate at `}` and require no separator escaping for adjacent `/` or `-` characters.

---

## 4. Operational Semantics & Transformer Contract

### 4.1 Fixed-Point Evaluation

Given pipeline $\mathcal{P} = [T_1, \dots, T_n]$ and initial document $D_0$:

$$D_{k+1} = T_n(\dots T_2(T_1(D_k))\dots)$$

1. **Normal Form:** Evaluation terminates at step $k$ when $D_{k+1} == D_k$.
2. **Boundedness (Anti-Recursion):** The engine MUST enforce a maximum iteration bound $M$ (default: `max_iterations = 32`). If $D_M \neq D_{M-1}$, evaluation MUST abort with `NonTerminationError`, reporting the nodes that changed between $D_{M-1}$ and $D_M$.
3. **Multiline Processing:** Multiline strings are scanned per line (preserving line breaks) unless a transformer explicitly declares multiline-span matching.

### 4.2 Transformer Contract

Every transformer $T$ MUST define:

1. **`_do_not_evaluate(value, keychain) -> bool`**: Guard predicate (MUST return `True` for hidden nodes).
2. **`_match(line)`**: Leftmost-first scanner matching `^(.*?)({match_regex})(.*)$`.
* **Strict Progress Invariant:** `match_regex` MUST NOT match the empty string `""`.


3. **`_extract(token)`**: Extracts structured parameters from the matched token.
* **No Silent Drop Rule:** Every token matched by `_match` MUST either succeed in `_extract` or raise a `SyntaxValidationError`.


4. **`_transform(params, keychain)`**: Produces the replacement node (`str`, `bytes`, `list`, `Tree`, or deletion sentinel).
5. **Purity Declaration (`pure: bool`)**: Impure transformers (e.g., `BangTransformer`, or custom `plumbum` shell transformers) SHOULD declare `pure = False` so the engine can isolate side effects (e.g., running impure passes only after pure passes stabilize, or once per call site).

### 4.1 Innermost-First Rule

A braced ValueRef is only reducible when its braced body contains no unevaluated )) directives. If a braced ValueRef contains )), the scanner skips the outer )){ and continues scanning inside it so inner directives reduce on the current pass, and the outer reference reduces on the next fixed-point pass.
---

## 5. Built-in Transformer Semantics

### 5.1 `ValueTransformer` (`value_ref` in scalar/list values)

1. **Lookup:**
* If `bracket_suffix` is a `keychain` (`[ctx]`), resolution is rooted at the subtree `ctx`.
* Otherwise, resolution searches the full document.
* *TBD:* Pin unqualified-key collision rule (first-match DFS vs. last-match DFS vs. validation warning).


2. **Wrap vs. Unwrap (`/`):**
* **Standalone value, no trailing `/` (`))a`):** Replaces the value with `{a: <subtree>}` (preserves target key).
* **Standalone value, trailing `/` (`))a/` or `)){a/}`):** Replaces the value with `<subtree>` (unwraps target key).
* **Interpolated inside a larger string (`)){a} text`):** Serializes the resolved value to a YAML string and concatenates.


3. **Stringification (`#`):**
* `))#target` serializes the resolved value (subtree, list, or scalar) and wraps it as a single-quoted string representation (`repr`-style).


4. **Slicing & Indexing (`[py_slice]` / `[int]`):**
* Applies standard Python `val[start:stop:step]` or `val[i]` to resolved `str` or `list` values.
* **Disambiguation:** If `bracket_suffix` contains `:` it is ALWAYS a `py_slice`. If it is an `int`, it acts as an index when the target resolves to a `str`/`list` (or negative index), and as a context key only if no numeric index applies.



### 5.2 `KeyTransformer` (`value_ref` in mapping keys)

Resolves `value_ref` tokens inside mapping keys. If key expansion produces a key that collides with an existing sibling key, *TBD: overwrite (last-write-wins) or raise `KeyCollisionError*`.

### 5.3 `AtTransformer` (`at_ref`)

* `))@` yields the current node's short key name.
* `)){@}` yields the current node's full keychain from root.
* `))@[-n]` / `)){@[-n]}` walks $n$ ancestors upward (list elements inherit their owning mapping key at depth `0`).
* Out-of-bounds negative indices MUST raise `ValidationError`.

### 5.4 `IfTransformer` & `IfKeyTransformer` (`if_expr`)

* Evaluates boolean expressions with `!`, `&`, `|`, `==`, `!=` and optional slicing on operands.
* *TBD:* Clarify operator precedence (`!` > `==`/`!=` > `&` > `|`) and whether unquoted branch tokens strictly require keychains or fall back to string literals.
* In key position (`IfKeyTransformer`), a trailing `/` strips the selected `yes:`/`no:` wrapper key; omitting `yes:`/`no:` treats the subtree as a guard block included iff the condition is true.

### 5.5 File Transformers (`Import`, `YAML`, `Plaintext`)

* All file paths MUST be relative (`./...`) to the directory of the YAML file containing the directive.
* `))+key: ./file.yaml#path` merges the referenced subtree into the parent mapping and removes the `))+key` placeholder.
* `./file.yaml#path` in a value or list embeds the referenced YAML subtree; a list of YAML embeds under a key merges them into a single mapping.
* `./file#` embeds raw file contents as a multiline string; directives inside the embedded text participate in subsequent fixed-point passes.

### 5.6 `BangTransformer` (`bang_call`)

Invokes a method defined on the active `YAMLator` subclass (`))!method(args...)`). String arguments MUST be quoted. Marked `pure = False`.

---

## 6. Static Validation (`.validate()`)

Validation runs **before** `.transform()` and MUST NOT execute impure transformers or shell commands (`plumbum`). It produces structured `ValidationIssue(severity, file, keychain, message)` records across three phases:

1. **Syntax Check:** Every non-hidden key and string value MUST tokenize cleanly under §3, with every `_match` accepted by `_extract`. Unclosed `{` or `[`, malformed slices, and empty matches are **Errors**.
2. **Dependency & Cycle Analysis:**
* Construct a directed graph $G = (V, E)$ where an edge $u \to v$ exists whenever node $u$ references keychain $v$ (or file $u$ imports file $v$).
* Any cycle detected via Tarjan's SCC / DFS is reported as an **Error** (`CircularDependencyError`).
* Note: Indirect references (`))))b//[a]`) cannot always be resolved statically and are guarded at runtime by `max_iterations`.


3. **Semantic Lints (Warnings):**
* Undefined static keychains (Warning, since `KeyTransformer` or `ImportTransformer` may materialize them at runtime).
* Ambiguous unqualified key references matching multiple paths in the tree.



---

## 7. YAML Conformance Test Suite Schema

Conformance tests are written in YAML and verified against the spec:

```yaml
<test-name>:
  spec_section: "5.1"               # optional traceability to SPEC.md
  transformer:                      # ordered list of transformers; omit for default pipeline
    - ValueTransformer
    - YAMLTransformer
    - ValueTransformer
  max_iterations: 32                # optional override
  skip: n                           # y | n
  input:                            # input YAML tree
    ...
  output:                           # expected output subtree / full tree
    ...
  expect_validation_errors:         # optional: for negative / validator tests
    - CircularDependencyError
  expect_runtime_error: null        # optional: e.g., NonTerminationError