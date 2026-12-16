from yamlgator.transformers import KeyTransformer
from ..constants import *
from ..tree import *
from .ValueTransformer import *
from ..lang.syntax import IfExpr, ParsedMatch, SyntaxParser
from ..lang.conditions import has_staged_ref, eval_condition
from . import DEBUG

from typing import Any

class IfTransformerException(Exception):
    pass

class _DEBUG:
    extract=False

class IfBase:
    def _resolve_tree(self, context_tree: Tree | None = None) -> Tree:
        if context_tree is not None:
            return context_tree
        ctx = getattr(self, "context", None)
        return ctx if ctx is not None else self

    def _resolve_cond_ref(
        self,
        target: str,
        key_context: str | None = None,
        context_tree: Tree | None = None,
    ) -> Any:
        path = target.strip("/")
        keychain = f"{key_context.strip('/')}/{path}/" if key_context else f"{path}/"
        tree = self._resolve_tree(context_tree)
        try:
            return tree.get(keychain)
        except KeyError:
            raise IfTransformerException

    def _resolve_branch(
        self,
        branch: str | None,
        context_tree: Tree | None = None,
    ) -> Any:
        if not branch:
            return ""
        # Quoted string literal -> strip quotes and return as-is
        if len(branch) >= 2 and branch[0] == branch[-1] and branch[0] in ("'", '"'):
            return branch[1:-1]
        # Unquoted -> try keychain lookup in context tree, fall back to literal (e.g. :DEBUG :INFO)
        tree = self._resolve_tree(context_tree)
        try:
            return tree.get(f"{branch.strip('/')}/")
        except KeyError:
            return branch

# TODO: using self.context needs tests
class IfTransformer(ValueTransformer,IfBase):
    name = 'transform_ifs'
    _syntax_parser = SyntaxParser()
    _ref_type = IfExpr
    _syntax_position = "value"

    def __init__(self, odict_or_tree=None, context_tree=None, **kwargs):
        odict_or_tree = OrderedDict() if odict_or_tree is None else odict_or_tree
        super().__init__(odict_or_tree)
        self.context = context_tree
        if DEBUG.IfTransformer:
            ic()

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "value", IfExpr)
        if expr is None or expr.cond_ast is None:
            return None
        # Defer until inner directives like ))@[-1] have been expanded
        if has_staged_ref(expr.cond_ast):
            return None
        _m = ParsedMatch(
            raw=str(token),
            _groups=(expr.cond_ast, expr.true_branch, expr.false_branch),
        )
        if DEBUG.IfTransformer:
            ic()
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m


    def _transform(self, parameters, keychain):
        cond_ast, true_branch, false_branch = parameters
        try:
            chosen = true_branch if eval_condition(cond_ast, self._resolve_cond_ref, self.context) else false_branch
        except IfTransformerException:
            return None
        _branch = self._resolve_branch(chosen) 
        if DEBUG.IfTransformer:
            ic()
            ic(_branch)
        return _branch

class IfTransformerUtility(IfTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.evaluate()

class IfKeyTransformer(KeyTransformer,IfBase):
    name = 'transform_if_keys'
    _syntax_position = "key"
    _ref_type = IfExpr

    def __init__(self, odict_or_tree=None, context_tree=None, **kwargs):
        super().__init__(odict_or_tree)
        self.context = context_tree

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "key", IfExpr)
        if expr is None or expr.cond_ast is None:
            return None
        if has_staged_ref(expr.cond_ast):
            return None
        return ParsedMatch(
            raw=str(token),
            _groups=(expr.cond_ast, "/" if expr.strip_wrapper else ""),
        )

    def _pre_evaluate(self, node, keychain):
        rebuilt = []
        changed = False

        for _node_key, _branches in node.items():
            # Note: we do not tokenize the key here; an `if` key is a single token
            _m = self._extract(_node_key)
            if _m is None:
                rebuilt.append((_node_key, _branches))
                continue

            if DEBUG.IfKeyTransformer:
                ic(_node_key)

            _cond_ast, _forward_slash = _m.groups()

            if DEBUG.IfKeyTransformer:
                ic(_cond_ast, _forward_slash)

            if isinstance(_branches, OrderedDict):
                branch_items = list(_branches.items())
                assert len(branch_items) < 3
                true_item = branch_items[0] if len(branch_items) >= 1 else None
                false_item = branch_items[1] if len(branch_items) == 2 else None
            else:
                true_item = None
                false_item = None

            try:
                _test_result = eval_condition(
                    _cond_ast, self._resolve_cond_ref, self.context
                )
            except Exception as e:
                if DEBUG.IfKeyTransformer:
                    ic(f"{_m.raw} failed. Leaving key unchanged", e)
                rebuilt.append((_node_key, _branches))
                continue

            if DEBUG.IfKeyTransformer:
                ic(_test_result)

            if _test_result is None:
                rebuilt.append((_node_key, _branches))
                continue

            changed = True

            if _test_result:
                if DEBUG.IfKeyTransformer:
                    ic(f"{_m.raw} is TRUE")

                if isinstance(_branches, str):
                    _msg = f"{keychain}/{_node_key} Error!"
                    ic(_msg)
                    raise IfTransformerException(_msg)

                selected_item = true_item
            else:
                if DEBUG.IfKeyTransformer:
                    ic(f"{_m.raw} is FALSE")
                selected_item = false_item

            if selected_item is None:
                # False condition with no else branch: omit key to drop it
                continue

            selected_key, selected_val = selected_item
            if not _forward_slash:
                rebuilt.append((selected_key, selected_val))
            elif isinstance(selected_val, OrderedDict):
                # Forward-slash syntax splices the branch's entries directly into `node`
                rebuilt.extend(selected_val.items())
            elif selected_val:
                rebuilt.append((selected_key, selected_val))

        if changed:
            node.clear()
            node.update(rebuilt)


class IfKeyTransformerUtility(IfKeyTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
