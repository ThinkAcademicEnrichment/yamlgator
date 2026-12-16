from ..constants import *
from .KeyChainTransformer import *

from . import DEBUG


class KeyTransformerException(Exception):
    pass

class KeyTransformer(KeyChainTransformer):
    name = "transform_keys"
    _syntax_parser = SyntaxParser()
    _syntax_position = "key"
    # keys and values look the same for this simple transformer
    _ref_type = ValueRef

    def __init__(self, odict_or_tree=None, context_tree=None, allow_tree_subs=False):
        super().__init__(odict_or_tree, context_tree, False)

    def _transform_key(self, node_key, keychain):
        tokenized_key = self._tokenize(node_key)
        if DEBUG.KeyTransformer:
            ic(tokenized_key)

        parts = []
        for token in tokenized_key:
            transformed = token
            match = self._extract(token)
            if match is not None:
                transformed = self._transform(match.groups(), keychain)

            if transformed is None:
                transformed = token
            elif isinstance(transformed, list):
                raise KeyTransformerException(
                    "Are you really trying to turn a list into a key?"
                )

            if DEBUG.KeyTransformer:
                ic(transformed)
            parts.append(str(transformed))

        return "".join(parts)

    def _pre_evaluate(self, node, keychain):
        if DEBUG.KeyTransformer:
            ic()
            ic(keychain, node.keys())

        if self._do_not_evaluate(node, keychain):
            return

        rebuilt = []
        changed = False

        for old_key, value in node.items():
            new_key = self._transform_key(old_key, keychain)
            if DEBUG.KeyTransformer:
                ic(old_key)
                ic(new_key)

            if new_key != old_key:
                changed = True
                if DEBUG.KeyTransformer:
                    ic(f"replacing {old_key} with {new_key}")
            rebuilt.append((new_key, value))

        if DEBUG.KeyTransformer:
            ic(changed)

        if changed:
            if DEBUG.KeyTransformer:
                ic(rebuilt)
            node.clear()
            node.update(rebuilt)

class KeyTransformerUtility(KeyTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)