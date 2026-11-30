from ..constants import *
from .ValueTransformer import *
from ..lang.syntax import SyntaxParser, ParsedMatch, FileEmbed

from . import DEBUG

class PathValueTransformerException(Exception):
    pass


class PathValueTransformer(ValueTransformer):
    root_dir = None
    exts = None
    _syntax_parser = SyntaxParser()
    _syntax_position = "value"
    _ref_type = FileEmbed

    def __init__(self, odict_or_tree):
        if self.exts is None: self.exts = tuple()
        super(PathValueTransformer,self).__init__(odict_or_tree)

    def select(self, stream, selector):
        raise NotImplemented

    def _do_not_evaluate(self,value,keychain):
        # don't try to pathtransform on multi=line strings
        if isinstance(value,str) and len(value.split('\n')) > 1:
            return True

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "value", FileEmbed)
        if expr is None:
            return None
        _m = ParsedMatch(
            raw=str(token),
            _groups=(expr.path,expr.fragment),
        )
        if DEBUG.YAMLTransformer:
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m

    def _transform(self, parameters, keychain):
        _path_str,_selector = parameters
        _path = pathlib.Path(_path_str)
        _ext = _path.name.split('.')[-1]
        if _ext == _path.name:
            _ext = None

        if DEBUG.PathValueTransformer:
            ic(_path)
            ic(_selector)
            ic(self.exts)

        if _ext and _ext not in self.exts:
            if DEBUG.PathValueTransformer:
                _msg = f'wrong ext {_ext}, not in {self.exts}'
                ic(_msg)
            return None
        # treat no extension as plaintext
        elif _ext is None and self.exts != PLAINTEXT_EXTENSIONS:
            if DEBUG.PathValueTransformer:
                _msg = f'no file extension but {self.exts} required'
                ic(_msg)
            return None

            return None

        # we handle absolute paths in yaml selectors
        if pathlib.Path(_path_str).is_absolute():
            _value_path = _path
        else:
            # there's always a root_dir set in the superclass
            _value_path = self.root_dir.joinpath(_path)

        try:
            with _value_path.open('r') as f:
                _new_value = self.select(f, _selector)
        except FileNotFoundError as e:
            if DEBUG.PathValueTransformer:
                ic(e)
            _new_value = None
        except KeyError as e:
            if DEBUG.PathValueTransformer:
                ic(e)
            _new_value = None
        return _new_value
