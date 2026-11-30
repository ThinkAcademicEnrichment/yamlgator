from ..constants import *
from ..tree import *
from .KeyTransformer import *
from .YAMLTransformer import *
from .ValueTransformer import *
from ..lang.syntax import ImportKey
from . import DEBUG

class ImportTransformer(KeyTransformer):
    name = 'transform_imports'
    _syntax_position = "key"
    _ref_type = ImportKey

    def __init__(self, odict_or_yamlator_or_tree=None, context_tree=None, allow_tree_subs=False, root_dir=None):
        if hasattr(odict_or_yamlator_or_tree, 'root_dir') and root_dir is None:
            self.root_dir = odict_or_yamlator_or_tree.root_dir
        else:
            root_dir = pathlib.Path('.') if root_dir is None else root_dir
            self.root_dir = pathlib.Path(root_dir).absolute()

        super(ImportTransformer,self).__init__(odict_or_yamlator_or_tree, context_tree)

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "key", ImportKey)

        if expr is None:
            return None

        # Note: we return the original token value including the import sigil
        # not just the key name
        _m = ParsedMatch(
            raw=str(token),
            _groups=(str(token),),
        )

        if DEBUG.ImportTransformer:
            ic(token)
            ic(expr)
            ic(_m.groups())
        return _m

    def _replace_node_key(self, node, node_key, _transformed_key):

        if DEBUG.ImportTransformer:
            ic()
            ic(node)
            ic(node_key)
            ic(_transformed_key)

        _value = node.pop(node_key)
        node = Tree(node).overlay(Tree(_transformed_key)).odict

        if DEBUG.ImportTransformer:
            ic(node)
 
    def _transform(self, parameters, keychain):
        _node_key, = parameters

        _selector_value = self.get(keychain + [_node_key,] + [''])

        if DEBUG.ImportTransformer:
            ic(keychain)
            ic(parameters)
            ic(_selector_value if not isinstance(_selector_value,Tree) else _selector_value.print())

        if not isinstance(_selector_value,Tree):
            _input_tree = Tree(OrderedDict({_node_key:_selector_value}))

            # for the evaluation of selectors and variables 
            ValueTransformer(_input_tree,context_tree=self).evaluate()
            YAMLTransformer(_input_tree,root_dir=self.root_dir).evaluate()

            _transformed_value = _input_tree.get([_node_key,''])
            _path,_selector = _selector_value.split('#')
            _new_root_dir = self.root_dir.joinpath(pathlib.Path(_path).parent)

        else:
            _transformed_value = _selector_value

        #recursively find more import directives
        ImportTransformer(_transformed_value,root_dir=self.root_dir).evaluate()

        if isinstance(_transformed_value,Tree):
            if DEBUG.ImportTransformer:
                ic(_transformed_value.print())

            _transformed_value = _transformed_value.odict

        return _transformed_value

    def _pre_evaluate(self, node, keychain):
        if DEBUG.ImportTransformer:
            ic()
            ic(keychain)
            ic(node.keys())

        if self._do_not_evaluate(node,keychain):
            return

        for _node_key in copy(list(node.keys())):
            _tmp_key = _node_key

            _tokenized_key = self._tokenize(_tmp_key)

            _transformed_token = None
            for _token in _tokenized_key:
                _transformed_token = _token
                _match = self._extract(_token)
                if _match is not None:
                    _transformed_token = self._transform(_match.groups(), keychain)

            if isinstance(_transformed_token,OrderedDict):
                self._replace_node_key(node,_node_key,_transformed_token)


class ImportTransformerUtility(ImportTransformer):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)