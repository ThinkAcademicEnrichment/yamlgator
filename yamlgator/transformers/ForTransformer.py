from yamlgator.transformers import KeyTransformer
from yamlgator.transformers import ValueTransformer
from ..constants import *
from ..tree import *
from .ValueTransformer import *
from .KeyTransformer import *
from ..lang.syntax import ForKey

# dict concat
from functools import reduce
import operator


from . import DEBUG

class ForTransformerException(Exception):
    pass


# TODO: using self.context needs tests
class ForKeyTransformer(KeyTransformer):
    name = "transform_fors"
    _syntax_position = "key"
    _ref_type = ForKey

    def __init__(self, odict_or_tree=None, context_tree=None, **kwargs):
        odict_or_tree = OrderedDict() if odict_or_tree is None else odict_or_tree
        super().__init__(odict_or_tree)
        self.context = context_tree
        if DEBUG.ForTransformer:
            ic(odict_or_tree)
            if context_tree:
                ic(context_tree.print())

    def _extract(self, token):
        expr = self._syntax_parser.parse_token(str(token), "key", ForKey)
        if expr is None:
            return None

        match = ParsedMatch(
            raw=str(token),
            _groups=(expr.var_name, expr.iterable, expr.concat_mode),
        )
        if DEBUG.ForTransformer:
            ic(token, expr, match.groups())
        return match

    def _transform(self, parameters, keychain):
        if DEBUG.ForTransformer:
            ic(parameters, keychain)
        loop_var, list_var, has_trailing_slash = parameters
        source = self.context if self.context is not None else self
        loop_vals = source.get([list_var, ""])
        if not isinstance(loop_vals, list):
            loop_vals = []
        return loop_var, loop_vals, has_trailing_slash

    def _pre_evaluate(self, node, keychain):
        if DEBUG.ForTransformer:
            ic(keychain)

        if self._do_not_evaluate(node, keychain):
            return

        rebuilt = []
        changed = False

        for node_key, value in node.items():
            # A `for` key is a single token by definition (no tokenization)
            match = self._extract(node_key)
            if match is None:
                rebuilt.append((node_key, value))
                continue

            if DEBUG.ForTransformer:
                ic(match)

            loop_var, loop_vals, has_trailing_slash = self._transform(
                match.groups(), keychain
            )
            # Never substitute empty values
            valid_vals = [v for v in loop_vals if v]

            if not valid_vals:
                rebuilt.append((node_key, value))
                continue

            changed = True
            spliced_items = self._unroll_branch(
                value, loop_var, valid_vals, has_trailing_slash
            )
            rebuilt.extend(spliced_items)

        if changed:
            node.clear()
            node.update(rebuilt)

    def _unroll_branch(self, body, loop_var, loop_vals, has_trailing_slash):
        for_body_tree = Tree(body)
        if DEBUG.ForTransformer:
            ic("Unrolling loop body", for_body_tree.print())

        unrolls = []
        for loop_val in loop_vals:
            unrolled = for_body_tree.copy()
            loop_ctx = Tree(OrderedDict({loop_var: loop_val}))

            ValueTransformer(unrolled, context_tree=loop_ctx).evaluate()
            KeyTransformer(unrolled, context_tree=loop_ctx).evaluate()

            if DEBUG.ForTransformer:
                ic(f"unrolling with {loop_val}", unrolled.print())
            unrolls.append(unrolled)

        if not has_trailing_slash:
            merged = reduce(operator.or_, (u.odict for u in unrolls))
            return list(merged.items())

        first_key, first_val = next(iter(unrolls[0].odict.items()))
        if isinstance(first_val, list):
            # List aggregation
            for unroll in unrolls[1:]:
                unrolls[0].aget(*next(iter(unroll.odict.items())))
            return list(unrolls[0].odict.items())

        if isinstance(first_val, str):
            # String concatenation
            aggregated = "".join(
                next(iter(u.odict.values())) for u in unrolls
            )
            return [(first_key, aggregated)]

        return []

class ForKeyTransformerUtility(ForKeyTransformer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args,**kwargs)
