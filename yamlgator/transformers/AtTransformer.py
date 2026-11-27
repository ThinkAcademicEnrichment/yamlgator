from ..constants import *
from .ValueTransformer import *
from ..lang.syntax import SyntaxParser,AtRef,ParsedMatch
from . import DEBUG

class AtTransformerException(Exception):
    pass


class AtTransformer(ValueTransformer):
    name = 'transform_ats'
    # @property
    # def match_regex(self):
    #     braced = rf"{LB}{REGEXES.AT}{RB}{SEP}?"

    #     unbraced = rf"{REGEXES.AT}"

    #     return rf"{OP}(?:{braced}|{unbraced})(?:\[[^]]*\])?" 

    # @property
    # def extract_regex(self):
    #     return rf"{OP}(?:({LB})@(?:\[(-?)(\d+)\])?({RB})|@(?:\[(-?)(\d+)\])?)"

    def _match(self, line):
        _m = self._syntax_parser.find_first(str(line), self._syntax_position, AtRef)
        if _m and DEBUG.KeyChainTransformer:
            ic(str(line))
            ic(_m.groups())
        return _m

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "value", AtRef)

        if expr is None:
            return None

        _m = ParsedMatch(
            raw=str(token),
            _groups=(expr.braced,expr.offset),
        )

        if DEBUG.AtTransformer:
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m

    def __init__(self, odict_or_tree=None, **kwargs):
        odict_or_tree = OrderedDict() if odict_or_tree is None else odict_or_tree
        super(AtTransformer, self).__init__(odict_or_tree)
        if DEBUG.AtTransformer:
            ic()

    def _transform(self, parameters, keychain):
        if  DEBUG.AtTransformer:
            ic(parameters)
            ic(keychain)

        # _l_brace,  _braced_sign, _braced_index, _r_brace, _unbraced_sign, _unbraced_index = parameters
        _is_braced, _index = parameters

        # _sign = _braced_sign or _unbraced_sign
        # _index = _braced_index or _unbraced_index

        _transformed_token = None

        if DEBUG.AtTransformer:
            ic(keychain)
            ic(_is_braced)
            ic(_index)
            # ic(_l_brace)
            # ic(_sign)
            # ic(_index)
            # ic(_r_brace)

        # TODO: Note that if we are making a keychain based on @
        # and there is a variable in the keychain, we need to 'reverse escape' the
        # path: key1/))key2//key3 , not key1/))key2/key3 ; we don't want ))key2/key3 to parse as a keychain !
        # if any(map(is_variable_token,keychain)):
        #     _old_keychain = copy(keychain)
        #     keychain = []
        #     for _key in _old_keychain:
        #         if is_variable_token(_key):
        #             keychain.append(_key + '/')
        #         else:
        #             keychain.append(_key)

        if _index:
            # _index = int(_index)
            # if _sign:
            #     _transformed_token = '/'.join(keychain[:-_index])
            # else:
            #     _transformed_token = '/'.join(keychain[:_index])
            _transformed_token = '/'.join(keychain[:_index])
        else:
            _transformed_token = '/'.join(keychain)

        # if not (_l_brace or _r_brace):
        if not _is_braced:
            _transformed_token = _transformed_token.split('/')[-1]

        if DEBUG.AtTransformer:
            ic(_transformed_token)

        return _transformed_token

class AtTransformerUtility(AtTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
