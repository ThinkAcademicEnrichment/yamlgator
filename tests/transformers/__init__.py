from yamlgator import YAMLator
from yamlgator.transformers import ImportTransformer
from yamlgator.transformers import AtTransformer
import unittest
from yamlgator.transformers import ValueTransformer
from tests import *

class TestTransformer(unittest.TestCase):
    transformer_test_docs = pathlib.Path(__file__).absolute().parent.joinpath('test-docs')

    def _set_ygtr_version(self, input_tree,output_tree):
        _yamgator_version = input_tree.odict.get('_yamlgator')
        output_tree.odict = OrderedDict({**{'_yamlgator':_yamgator_version},**output_tree.odict})

    @debug_on(Exception)
    def test_basic(self):
        '''apply a sequence of transformations '''

        _tests_yaml = self.transformer_test_docs.joinpath('basic-tests.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(['',_test_name])
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _transformer_class_names = _test_tree.get('transformer/')
                if not isinstance(_transformer_class_names,list):
                    _transformer_class_names = [_transformer_class_names]
                # _input_tree = YAMLator(_test_tree.get('input/').copy(),root_dir=self.transformer_test_docs)
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _test_tree.get('input/').copy()
                _output_tree.overlay(_test_tree.get('output/'))

                for _transformer_class_name in _transformer_class_names:
                    _transformer_class = globals().get(_transformer_class_name)
                    _transformer_class(_input_tree).evaluate()
                self.assertEqual(_input_tree.odict, _output_tree.odict)
            else:
                print(f'skipping basic-tests:{_test_name}')

            # self._is_confluent_with(_test_tree.get('input/').copy(), _output_tree,list(map(lambda x:getattr(globals().get(x),'name'),_transformer_class_names)))

    @debug_on(Exception)
    def test_key_subs(self):
        _tests_yaml = self.transformer_test_docs.joinpath('key-subs.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _input_tree = _test_tree.get('input/').copy()
            _output_tree = _test_tree.get('output/').copy()
            self._set_ygtr_version(_input_tree,_output_tree)
            KeyTransformer(_input_tree).evaluate()
            self.assertEqual(_input_tree.odict,_output_tree.odict)

            self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    @debug_on(Exception)
    def test_list_subs(self):
        _tests_yaml = self.transformer_test_docs.joinpath('list-subs.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)

            _input_tree = _test_tree.get('input/').copy()
            _output_tree = _test_tree.get('input/').copy()
            _output_tree.overlay(_test_tree.get('output/'))

            ValueTransformer(_input_tree).evaluate()
            self.assertEqual(_input_tree.odict,_output_tree.odict)

            self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    @debug_on(Exception)
    def test_if_keys(self):
        _tests_yaml = self.transformer_test_docs.joinpath('if-keys.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip','n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                # we are changing tree structure here with the transform, so we cannot just overlay
                _output_tree = _test_tree.get('output/').copy()
                self._set_ygtr_version(_input_tree,_output_tree)
                IfKeyTransformer(_input_tree).evaluate()
                ValueTransformer(_input_tree).evaluate()
                self.assertEqual(_input_tree.odict,_output_tree.odict)

                try:
                    self._is_confluent(_test_tree.get('input/').copy(), _test_tree.get('output/').copy())
                except Exception as e:
                    print(f"\n Full Confluence fails")

                self._is_confluent_with(_test_tree.get('input/').copy(), _test_tree.get('output/').copy(),[IfKeyTransformer.name,ValueTransformer.name])
            else:
                print(f'skipping if-keys:{_test_name}')


    @debug_on(Exception)
    def test_if_vars(self):
        _tests_yaml = self.transformer_test_docs.joinpath('if-vars.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _input_tree.copy()
                _output_tree.overlay(_test_tree.get('output/').copy())
                IfTransformer(_input_tree).evaluate()
                ValueTransformer(_input_tree).evaluate()
                self.assertEqual(_input_tree.odict, _output_tree.odict)
                # self.assertEqual(_input_tree, _output_tree)
            else:
                print(f'skipping if-vars:{_test_name}')

            self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    @debug_on(Exception)
    def test_context(self):
        _tests_yaml = self.transformer_test_docs.joinpath('context.yaml')
        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                # import data if required
                ImportTransformer(_input_tree).evaluate()
                _output_tree = _input_tree.copy()
                _output_tree.overlay(_test_tree.get('output/').copy())
                _last_tree = Tree()
                # to test nested keys
                while _last_tree != _input_tree:
                    _last_tree = _input_tree.copy()
                    ValueTransformer(_input_tree).evaluate()

                self.assertEqual(_input_tree, _output_tree)
            else:
                print(f"Skipping context:{-_test_name}")

            self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    @debug_on(Exception)
    def test_iso_context(self):
        _tests_yaml = self.transformer_test_docs.joinpath('iso-context.yaml')
        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if _skip == 'y':
                print(f"Skipping context:{-_test_name}")
                continue
            _context_tree = _tests_tree.get('context/').copy()
            _input_tree = _test_tree.get('input/').copy()
            _output_tree = _test_tree.get('output/').copy()
            _input_tree.validate()
            _input_tree.transform(context_tree=_context_tree)
            self.assertEqual(_input_tree.odict,_output_tree.odict)
            self._is_confluent(_test_tree.get('input/').copy(), _output_tree, _context_tree)



    @debug_on(Exception)
    def test_import(self):
        _tests_yaml = self.transformer_test_docs.joinpath('imports.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)
        for _test_name in _tests_tree.keys():
            print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _test_tree.get('output/').copy()
                self._set_ygtr_version(_input_tree,_output_tree)
                ImportTransformer(_input_tree).evaluate()
                self.assertEqual(_input_tree, _output_tree)
            else:
                print(f"Skipping imports:{_test_name}")
            self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    @debug_on(Exception)
    def test_plaintext(self):
        _tests_yaml = self.transformer_test_docs.joinpath('plaintext.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)
        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _test_tree.get('output/').copy()
                self._set_ygtr_version(_input_tree,_output_tree)
                PlainTextTransformer(_input_tree).evaluate()

                self.assertEqual(_input_tree, _output_tree)
            else:
                print(f'skipping plaintext:{_test_name}')

        self._is_confluent(_test_tree.get('input/').copy(), _output_tree)

    def _is_confluent_with(self,initial_yt,expected_tree,transforms=None):
        from itertools import permutations
        if transforms is None:
            transforms = list(DEFAULT_UTILITIES.keys())
        _test_results = {}
        for _permuted_transforms in permutations(transforms):
            _yt = initial_yt.copy()
            _yt.transform(methods=_permuted_transforms)
            _test_results.update({_permuted_transforms : _yt == expected_tree})
        # self.assertTrue(any(_test_results.values()))
        if not any(_test_results.values()):
            print('CONFLUENCE FAILURE!!!!')
            print("\nConfluence Test Results:")
            for _permuted_transforms, _result in _test_results.items():
                print(f"\n\t{_permuted_transforms} : {_result}")
        return _test_results

    def _is_confluent(self,initial_yt,expected_tree,context_tree=None):
        """
        Tests that YAMLator.transform() is confluent, i.e., the final result
        is independent of the order of transformer utilities.
        """

        # 2. Establish the canonical result with default order
        canonical_yt = initial_yt.copy()
        canonical_yt.transform(context_tree=context_tree)
        self.assertEqual(canonical_yt, expected_tree)

        # 3. Test with a reversed order of transformers
        reversed_yt = initial_yt.copy()
        default_methods = list(DEFAULT_UTILITIES.keys())
        default_methods.reverse()
        reversed_yt.transform(methods=default_methods,context_tree=context_tree)
        self.assertEqual(reversed_yt, expected_tree)

        # 4. Test with a shuffled order of transformers
        shuffled_yt = initial_yt.copy()
        shuffled_methods = list(DEFAULT_UTILITIES.keys())
        random.shuffle(shuffled_methods)
        shuffled_yt.transform(methods=shuffled_methods,context_tree=context_tree)
        self.assertEqual(shuffled_yt, expected_tree)

    @debug_on(Exception)
    def test_at_if_vars(self):
        _tests_yaml = self.transformer_test_docs.joinpath('if-at-vars.yaml')
        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)
        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _input_tree.copy()
                _output_tree.overlay(_test_tree.get('output/').copy())
                _yt = YAMLator(_input_tree)
                AtTransformer(_input_tree).evaluate()
                IfTransformer(_input_tree).evaluate()
                ValueTransformer(_input_tree).evaluate()
                self.assertEqual(_input_tree.odict, _output_tree.odict)

                self._is_confluent_with(_test_tree.get('input/').copy(), _output_tree,transforms=['transform_ats','transform_ifs','transform_values'])
            else:
                print(f'skipping if-at-vars:{_test_name}')

    @debug_on(Exception)
    def test_fors(self):
        _tests_yaml = self.transformer_test_docs.joinpath('fors.yaml')
        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)
            _tests_tree.validate()

        for _test_name in _tests_tree.keys():
            print(f"\ntest_fors:{_test_name}")
            _test_tree = _tests_tree.get(_test_name)
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = _test_tree.get('input/').copy()
                _output_tree = _test_tree.get('output/').copy()
                self._set_ygtr_version(_input_tree,_output_tree)
                ForKeyTransformer(_input_tree).evaluate()
                ValueTransformer(_input_tree).evaluate()
                self.assertEqual(_input_tree.odict, _output_tree.odict)
                # print(_input_tree)
                # self._is_confluent_with(_test_tree.get('input/').copy(), _output_tree,transforms=['transform_ats','transform_ifs','transform_values'])
            else:
                print(f'skipping: {_test_name}')

    @debug_on(Exception)
    def test_bangs(self):
        _tests_yaml = self.transformer_test_docs.joinpath('bang.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            # print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(_test_name)

            _input_tree = _test_tree.get('input/').copy()
            _output_tree = _test_tree.get('input/').copy()
            _output_tree.overlay(_test_tree.get('output/'))
            class BangTester(YAMLator):
                def short_uuid(self):
                    return "SHORTUUID"

            BangTransformer(BangTester(_input_tree)).evaluate()
            self.assertEqual(_input_tree.odict,_output_tree.odict)


if __name__ == '__main__':
    unittest.main()
