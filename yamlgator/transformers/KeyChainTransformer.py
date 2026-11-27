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

    # @property
    # def match_regex(self):

    #     # Braced path/expression (allows inner content up to '}', plus optional trailing '/')
    #     braced = rf"{LB}[^{RB}]+{RB}{SEP}?"

    #     # Unbraced keychain + key + optional trailing '/'
    #     unbraced = rf"(?:{REGEXES.KEYCHAIN})?{REGEXES.KEY}{SEP}?"

    #     return rf"{OP}[#]?(?:{braced}|{unbraced})(?:\[[^]]*\])?" 

    # @property
    # def extract_regex(self):
    #     braced_path = rf"{LB}([^{RB}]+){RB}{SEP}?"
    #     unbraced_path = rf"((?:{REGEXES.KEYCHAIN})?{REGEXES.KEY}{SEP}?)"

    #     return  (
    #         rf"{OP}"
    #         rf"([#]?)"
    #         rf"(?:{braced_path}|{unbraced_path})"
    #         rf"(?:\[({REGEXES.DATA_INDEX})\])?"
    #     )
         
    def __init__(self, odict_or_tree=None, context_tree=None, allow_tree_subs=True):
        super().__init__(odict_or_tree)
        self.context = context_tree
        self.allow_tree_subs = allow_tree_subs

    def _do_not_evaluate(self, value, keychain):
        # do not evaluate inside unevaluated conditionals
        if keychain and keychain[-1].startswith('_'):
            # if DEBUG.KeyChainTransformer:
            #     _msg = f'NOT EVALUATING {keychain}'
            #     ic(_msg)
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

        if DEBUG.AtTransformer:
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m

    # def _match(self, line):
    #     _m = re.match(rf"^(.*?)({self.match_regex})(.*)$", str(line))

    #     if _m:
    #         if DEBUG.KeyChainTransformer:
    #             ic(str(line))
    #             ic(_m.groups())
    #     return _m

    # def _extract(self, token):
    #     _m = re.match(self.extract_regex,str(token))
    #     if _m:
    #         if DEBUG.KeyChainTransformer:
    #             ic(token)
    #             ic(_m.groups())

    #     return _m

    def _transform(self, parameters, keychain):
        if DEBUG.KeyChainTransformer:
            ic(parameters)

        # try:
        #     _str_op, _p, _q, _data_index = parameters
        #     _keychain_param = _p if _p else _q
        # except ValueError:
        #     _keychain_param, _data_index = parameters
        #     _str_op = None

        _is_stringified, _is_braced, _keychain_param, _data_index, _has_trailing_slash = parameters

        _local_context = self if not self.context else self.context

        _slice = None
        _local_context_keychain = None

        if _data_index is not None:
            if isinstance(_data_index,SliceSpec):
                _slice = _data_index.to_slice()
            elif isinstance(_data_index,int):
                _slice = _data_index
            # slices take precedence so try to match first!
            # _m = re.match(REGEXES.SLICE, _data_index)
            # if _m:
            #     # we found a slice
            #     _slice = _data_index
            #     if DEBUG.KeyChainTransformer:
                    # ic(_slice)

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

        elif isinstance(_substitution_value, str):
            if _is_stringified:
                if DEBUG.KeyChainTransformer:
                    _msg = 'Found a string op #'
                    ic(_msg)
                _substitution_value = repr(_substitution_value)

        if _slice is not None:
            if DEBUG.KeyChainTransformer:
                _msg = f'found a slice '
                ic(_msg)
            _substitution_value = eval(f"_substitution_value[{_slice}]")

        if DEBUG.KeyChainTransformer:
            ic(_substitution_value)

        return _substitution_value
