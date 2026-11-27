from ..constants import *
from .PathValueTransformer import *

from . import DEBUG

class PlainTextTransformerException(Exception):
    pass


class PlainTextTransformer(PathValueTransformer):
    name = 'transform_plaintext'
    ext = None

    def __init__(self, odict_or_yamlator_or_tree, context_tree=None, allow_tree_subs=False,root_dir=None):

        if hasattr(odict_or_yamlator_or_tree, 'root_dir') and root_dir is None:
            self.root_dir = odict_or_yamlator_or_tree.root_dir
        else:
            root_dir = pathlib.Path('.') if root_dir is None else root_dir
            self.root_dir = pathlib.Path(root_dir).absolute()

        super(PlainTextTransformer,self).__init__(odict_or_yamlator_or_tree)

        if DEBUG.PlainTextTransformer:
            ic(self.__class__)
            ic(self.ext)
            ic(self.root_dir)


    def select(self, stream, keychain):
        if DEBUG.PlainTextTransformer:
            ic()
            ic(keychain)

        # let's avoid a syscall that's going to fail
        if any(map(is_variable_token,keychain.split('/'))):
            if DEBUG.PlainTextTransformer:
                _msg = f'found unsubbed vars'
                ic(_msg)
                ic(keychain)
            return None

        _stream_path = pathlib.Path(stream.name)

        _plain_text = stream.read()

        if DEBUG.PlainTextTransformer:
            ic(_stream_path)
            ic(_plain_text)

        return _plain_text


class PlainTextTransformerUtility(PlainTextTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)