from ..constants import *
from .ValueTransformer import *
from ..lang.syntax import SyntaxParser,AtRef,ParsedMatch
from . import DEBUG

class AtTransformerException(Exception):
    pass


class AtTransformer(ValueTransformer):
    name = 'transform_ats'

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

        _is_braced, _index = parameters

        _transformed_token = None

        if DEBUG.AtTransformer:
            ic(keychain)
            ic(_is_braced)
            ic(_index)

        if _index:
            _transformed_token = '/'.join(keychain[:_index])
        else:
            _transformed_token = '/'.join(keychain)

        if not _is_braced:
            _transformed_token = _transformed_token.split('/')[-1]

        if DEBUG.AtTransformer:
            ic(_transformed_token)

        return _transformed_token

class AtTransformerUtility(AtTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
