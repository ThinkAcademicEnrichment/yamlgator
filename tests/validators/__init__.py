from tests import *
import io
import random


class TestValidator(unittest.TestCase):
    tests_dir = pathlib.Path(__file__).absolute().parent.joinpath('test-docs')
    transformer_test_docs = pathlib.Path(__file__).absolute().parent.parent.joinpath('transformers/test-docs')

    def _set_ygtr_version(self, input_tree,output_tree):
        _yamgator_version = input_tree.odict.get('_yamlgator')
        output_tree.odict = {**{'_yamlgator':_yamgator_version},**output_tree.odict}


    @debug_on(Exception)
    def test_basic(self):
        '''validate basic tests '''

        _tests_yaml = self.transformer_test_docs.joinpath('basic-tests.yaml')
        ic(_tests_yaml)

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            _test_tree = _tests_tree.get(['',_test_name])
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = YAMLator(_test_tree.get('input/').copy(),root_dir=self.transformer_test_docs)
                _all_issues = _input_tree.validate()
                if _all_issues:
                    print(f"\nbasic-tests:{_test_name} validation issues")
                for _issue in _all_issues:
                    print(f"\t{_issue}")
            else:
                print(f'skipping validation of basic-tests:{_test_name}')

    @debug_on(Exception)
    def test_issues(self):
        '''validate issues'''

        _tests_yaml = self.tests_dir.joinpath('issues.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            _test_tree = _tests_tree.get(['',_test_name])
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _input_tree = YAMLator(_test_tree.get('input/').copy(),root_dir=self.tests_dir)
                _all_issues = _input_tree.validate()
                _issue_names = [result.issue_type.name for result in _all_issues]
                for _issue_name in _issue_names:
                    self.assertIn(_issue_name, _test_tree.get('validation-issues/'))
            else:
                print(f'skipping validation of issues:{_test_name}')

    @debug_on(Exception)
    def test_ignore_ifkeys(self):
        '''apply a sequence of transformations '''

        _tests_yaml = self.tests_dir.joinpath('ignore-ifkeys.yaml')

        with _tests_yaml.open('r') as f:
            _tests_tree = YAMLator.load(f)

        for _test_name in _tests_tree.keys():
            print(f"\n{_test_name}")
            _test_tree = _tests_tree.get(['',_test_name])
            _skip = _test_tree.uget('skip', 'n')
            if not _skip == 'y':
                _transformer_class_names = _test_tree.get('transformers/')
                if not isinstance(_transformer_class_names,list):
                    _transformer_class_names = [_transformer_class_names]

                _input_tree = YAMLator(_test_tree.get('input/').copy(),root_dir=self.tests_dir)
                _output_tree = _test_tree.get('output/').copy()
                self._set_ygtr_version(_input_tree,_output_tree)

                for _transformer_class_name in _transformer_class_names:
                    _transformer_class = globals().get(_transformer_class_name)
                    _transformer_class(_input_tree).evaluate()
                self.assertEqual(_input_tree, _output_tree)
            else:
                print(f'skipping ignore-ifkeys:{_test_name}')
if __name__ == '__main__':
    unittest.main()
