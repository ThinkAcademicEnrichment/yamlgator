from yamlgator.lang.syntax import SliceSpec
from functools import _make_key
from ..constants import *
from ..tree import *
from .Transformer import *

from . import DEBUG
from ..lang.syntax import SyntaxParser,ValueRef,ParsedMatch

class _DEBUG:
    syntax_parser = True

class KeyChainTransformer(Transformer):
    _syntax_parser = SyntaxParser()
    _syntax_position = "value"  # override to "key" on KeyTransformer
    _ref_type = ValueRef

    def __init__(self, odict_or_tree=None, context_tree=None, allow_tree_subs=True):
        super().__init__(odict_or_tree)
        self.context = context_tree
        self.allow_tree_subs = allow_tree_subs

    def _has_unevaluated_directive(self, val) -> bool:
        if isinstance(val, str):
            return "))" in val
        if isinstance(val, list):
            return any(self._has_unevaluated_directive(item) for item in val)
        return False

    def _do_not_evaluate(self, value, keychain):
        # do not evaluate under hidden keys
        if keychain and any(map(lambda x:x.startswith('_'),keychain)):
            if DEBUG.KeyChainTransformer:
                _msg = f'NOT EVALUATING {keychain}'
                ic(_msg)
            return True
        # avoid ifs
        elif keychain and any(list(map(lambda key:key.startswith('))?'),keychain))):
            if DEBUG.KeyChainTransformer:
                _msg = f'NOT EVALUATING {keychain}'
                ic(_msg)
            return True
        #avoid fors
        elif keychain and any(list(map(lambda key:key.startswith('))$'),keychain))):
            if DEBUG.KeyChainTransformer:
                _msg = f'NOT EVALUATING {keychain}'
                ic(_msg)
            return True
        return False

    def _match(self, line):
        _m = self._syntax_parser.find_first(str(line), self._syntax_position, self._ref_type)
        if _m and DEBUG.KeyChainTransformer:
            ic(str(line))
            ic(_m.groups())
        return _m

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "value", ValueRef)

        if expr is None:
            return None

        _m = ParsedMatch(
            raw=str(token),
            _groups=(expr.stringify,expr.braced,expr.target,expr.index,expr.trailing_slash),
        )

        if DEBUG.KeyChainTransformer:
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m

    def _transform(self, parameters, keychain):
        if DEBUG.KeyChainTransformer:
            ic(parameters)

        _is_stringified, _is_braced, _keychain_param, _data_index, _has_trailing_slash = parameters

        _local_context = self if not self.context else self.context
        
        _slice = None
        _local_context_keychain = None


        # we subbing from a static unevalued key? Then it's ok to sub in unevaluated bangs
        _is_static_target = _keychain_param.strip('/').split('/')[-1][0] == '_'
        if DEBUG.KeyChainTransformer:
            ic(_keychain_param)
            ic(_is_static_target)
            ic(_has_trailing_slash)

        if _data_index is not None:
            if isinstance(_data_index,SliceSpec):
                _slice = _data_index.to_slice()
            elif isinstance(_data_index,int):
                _slice = _data_index
            else:
                # we found a local context
                _local_context_keychain = _data_index
                try:
                    if self.context:
                        _local_context = self.context.get(_local_context_keychain)
                    else:
                        _local_context = self.get(_local_context_keychain)

                    assert isinstance(_local_context,Tree)

                    if DEBUG.KeyChainTransformer:
                        ic(_local_context.print())
                except KeyError:
                    if DEBUG.KeyChainTransformer:
                        _msg = f'cannot find local context key {_local_context_keychain} in global context'
                        ic(_msg)
                    return None

        _substitution_value = None

        try:
            _substitution_value = _local_context.get(_keychain_param)
        except KeyError:
            if DEBUG.KeyChainTransformer:
                _msg = f'cannot find key {_keychain_param}'
                ic(_msg)
            return None

        if DEBUG.KeyChainTransformer:
            ic(_substitution_value)

        if isinstance(_substitution_value, OrderedDict):
            _substitution_value = str(Tree(_substitution_value))
            if DEBUG.KeyChainTransformer:
                _msg = 'found an ordereddict substitution'
                ic(_msg)

        elif isinstance(_substitution_value, Tree):
            # this is too ensure trees are substituted with ))# syntax are subbed as single line strings so bangs can use them are inputs
            if _is_stringified:
                if DEBUG.KeyChainTransformer:
                    _msg = 'Found a string op #'
                    ic(_msg)
                _substitution_value = repr(_substitution_value.dump())
            if DEBUG.KeyChainTransformer:
                _msg = 'found a tree substitution'
                ic(_msg)
                ic(self.allow_tree_subs)
            if not self.allow_tree_subs:
                if DEBUG.KeyChainTransformer:
                    _msg = "disallowing tree sub"
                    ic(_msg)
                _substitution_value = None
        elif isinstance(_substitution_value, list):
            if _is_stringified:
                if DEBUG.KeyChainTransformer:
                    _msg = 'Found a string op #'
                    ic(_msg)
                _substitution_value = repr(yaml.dump(_substitution_value))
        elif isinstance(_substitution_value,str):
            if self._has_unevaluated_directive(_substitution_value) and not _is_static_target:
                _msg = f"skipping {_substitution_value}"
                ic(_msg)
                _substitution_value = None
                # return _substitution_value

            # if _is_stringified:
            #     if DEBUG.KeyChainTransformer:
            #         _msg = 'Found a string op #'
            #         ic(_msg)
            #     _substitution_value = repr(_substitution_value)
            # elif _substitution_value.startswith('))!') and not _is_static_target:
            #     if DEBUG.KeyChainTransformer:
            #         _msg = f'Found unevaled bang'
            #         ic(_msg)
            #     _substitution_value = None
            elif _has_trailing_slash and not _substitution_value.endswith('/') and _is_static_target:
                if DEBUG.KeyChainTransformer:
                    _msg = f'Replacing trailing slash'
                    ic(_msg)
                _substitution_value = _substitution_value + '/'
            # elif not '))' in _substitution_value:

        if _substitution_value is not None and _slice is not None:
            if DEBUG.KeyChainTransformer:
                _msg = f'found a slice '
                ic(_msg)
            _substitution_value = eval(f"_substitution_value[{_slice}]")

        if DEBUG.KeyChainTransformer:
            ic(_substitution_value)

        return _substitution_value
