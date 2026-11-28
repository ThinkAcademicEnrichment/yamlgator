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

# TODO: using self.context needs tests
class IfTransformer(ValueTransformer):
    name = 'transform_ifs'
    _syntax_parser = SyntaxParser()
    _syntax_position = "value"

    def __init__(self, odict_or_tree=None, context_tree=None, **kwargs):
        odict_or_tree = OrderedDict() if odict_or_tree is None else odict_or_tree
        super().__init__(odict_or_tree)
        self.context = context_tree
        if DEBUG.IfTransformer:
            ic()

    def _match(self, line):
        _m = self._syntax_parser.find_first(str(line), self._syntax_position, IfExpr)
        if _m and DEBUG.IfTransformer:
            ic()
            ic(str(line))
            ic(_m.groups())
        return _m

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

    def _resolve_cond_ref(self, target: str, context: str | None) -> Any:
        path = target.strip("/")
        keychain = f"{context.strip('/')}/{path}/" if context else f"{path}/"
        try:
            return self.get(keychain)
        except KeyError:
            return False  # or raise, depending on your desired missing-key semantics

    def _transform(self, parameters, keychain):
        cond_ast, true_branch, false_branch = parameters
        chosen = true_branch if eval_condition(cond_ast, self._resolve_cond_ref) else false_branch
        _branch = self._resolve_branch(chosen) 
        if DEBUG.IfTransformer:
            ic()
            ic(_branch)
        return _branch

    def _resolve_branch(self, branch: str | None) -> Any:
        if not branch:
            return ""
        # Quoted string literal -> strip quotes and return as-is
        if len(branch) >= 2 and branch[0] == branch[-1] and branch[0] in ("'", '"'):
            return branch[1:-1]
        # Unquoted -> try keychain lookup, fall back to literal (e.g. :DEBUG :INFO)
        try:
            return self.get(f"{branch.strip('/')}/")
        except KeyError:
            return branch


class IfTransformerUtility(IfTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.evaluate()

class IfKeyTransformer(IfTransformer):
    name = 'transform_if_keys'
    _syntax_position = "key"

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

    def _replace_node_key(self, node, node_key, new_node_key, new_key_value):

        if DEBUG.IfKeyTransformer:
            ic(node_key)
            ic(new_node_key)
            ic(new_key_value)

        _node_copy = deepcopy(node)
        _key_index = list(_node_copy.keys()).index(node_key)

        for _key in list(_node_copy.keys())[:_key_index]:
            if DEBUG.IfKeyTransformer:
                _msg = f'moving {_key}'
                ic(_msg)
            _value = node.pop(_key)
            node[_key] = _value

        if DEBUG.IfKeyTransformer:
            _msg = f'replacing {node_key} with {new_key_value}'
            ic(_msg)

        _ = node.pop(node_key)
        if not isinstance(new_key_value,OrderedDict):
            node[new_node_key] = new_key_value
        else:
            for _key in new_key_value.keys():
                node[_key] = new_key_value.get(_key)

        for _key in list(_node_copy.keys())[_key_index + 1:]:
            if DEBUG.IfKeyTransformer:
                _msg = f'moving {_key}'
                ic(_msg)
            _value = node.pop(_key)
            node[_key] = _value

    def _value_evaluate(self, value, keychain):
        pass

    def _pre_evaluate(self,node,keychain):

        if any(map(lambda x: x.startswith('))?'), node.keys())):
            if DEBUG.IfKeyTransformer:
                ic()
                ic(self.__class__)
                ic(keychain)
                ic(node.keys())
        else:
            return None

        for _node_key in copy(list(node.keys())):
            if not _node_key.startswith('))?'):
                continue
            if DEBUG.IfKeyTransformer:
                ic(_node_key)

            _transformed_lines = []
            _transformed_key = []
            _if = True

            _token = _node_key

            _transformed_token = _token
            _m = self._extract(_token)
            _parameters = _m.groups()
            _cond_ast, _forward_slash = _parameters

            if DEBUG.IfKeyTransformer:
                ic(_cond_ast)
                ic(_forward_slash)

            _node_copy = deepcopy(node)
            _key_index = list(_node_copy.keys()).index(_node_key)
            _branches = node.get(_node_key)

            if isinstance(_branches,OrderedDict):
                assert len(list(_branches.keys())) < 3
                if not _forward_slash:
                    _true_branch = OrderedDict({list(_branches.keys())[0]: list(_branches.values())[0]})
                else:
                    _true_branch = list(_branches.values())[0]
                if len(list(_branches.keys())) == 2:
                    if not _forward_slash:
                        _false_branch = OrderedDict({list(_branches.keys())[1]:list(_branches.values())[1]})
                    else:
                        _false_branch = list(_branches.values())[1]
                else:
                    _false_branch = None
            else:
                _true_branch = _branches
                _false_branch = None

            if DEBUG.IfKeyTransformer:
                ic(_branches)
                ic(_key_index)
                ic(_forward_slash)
                ic(_true_branch)
                ic(_false_branch)

            try:
                _test_result = eval_condition(_cond_ast, self._resolve_cond_ref)
            except Exception as e:
                if DEBUG.IfKeyTransformer:
                    _msg = f'{_m.raw} failed. Returning None'
                    ic(_msg)
                    ic(e)
                return None

            if DEBUG.IfKeyTransformer:
                ic(_test_result)

            if _test_result is None:
                return None

            if _test_result:

                if DEBUG.IfKeyTransformer:
                    _msg = f'{_m.raw} is TRUE'
                    ic(_msg)

                if isinstance(_branches, str):
                    _msg = f"{keychain}/{_node_key} Error!"
                    ic(_msg)
                    raise IfTransformerException(_msg)

                # are we key order preserving here? NO! fix it...
                if _if:
                    if not _forward_slash:
                        self._replace_node_key(node,_node_key,list(_branches.keys())[0],_true_branch)
                    else:
                        self._replace_node_key(node, _node_key, None, _true_branch)

                elif not _if:
                    if _false_branch:
                        if not _forward_slash:
                            self._replace_node_key(node, _node_key,list(_branches.keys())[1], _false_branch)
                        else:
                            self._replace_node_key(node, _node_key, None, _false_branch)

                    else:
                        _ = node.pop(_node_key)

            else:

                if DEBUG.IfKeyTransformer:
                    _msg = f'{_m.raw} is FALSE'
                    ic(_msg)

                if not _if:
                    if not _forward_slash:
                        self._replace_node_key(node, _node_key,list(_branches.keys())[0], _true_branch)
                    else:
                        self._replace_node_key(node, _node_key, None, _true_branch)
                elif _if:
                    if _false_branch:
                        if not _forward_slash:
                            self._replace_node_key(node, _node_key,list(_branches.keys())[1], _false_branch)
                        else:
                            self._replace_node_key(node, _node_key, None, _false_branch)
                    else:
                        _ = node.pop(_node_key)


class IfKeyTransformerUtility(IfKeyTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
