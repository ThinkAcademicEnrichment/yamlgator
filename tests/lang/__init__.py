from os import stat
from tests import debug_on
import os
import unittest
from pathlib import Path
from typing import Mapping
import yaml
from yamlgator import YAMLator
from yamlgator.lang.validator import validate_tree
from yamlgator.validators.AbstractValidator import scan_tree



class TestSyntaxValidation(unittest.TestCase):
    tests_dir = Path(__file__).parent
    show_trace = bool(os.environ.get("YAMLGATOR_TRACE"))


    @debug_on(Exception)
    def test_existing_basic_tests_parse_cleanly(self):
        """Every valid test input in basic-tests.yaml must pass syntax validation."""
        tests_yaml = self.tests_dir / ".." / "transformers" / "test-docs" /"basic-tests.yaml"
        if not tests_yaml.exists():
            self.skipTest(f"{tests_yaml} not found")

        with tests_yaml.open("r") as f:
            tests_tree = YAMLator.load(f)

        for test_name in tests_tree.keys():
            test_tree = tests_tree.get(["", test_name])
            if test_tree.uget("skip", "n") == "y":
                continue

            with self.subTest(test=test_name):
                input_tree = test_tree.get("input/")
                report = validate_tree(input_tree)

                if self.show_trace:
                    print(f"\n=== basic-tests:{test_name} ===")
                    print(report.format_trace())

                self.assertEqual(
                    report.errors,
                    [],
                    msg=f"Unexpected syntax errors in '{test_name}': {report.errors}",
                )


    @debug_on(Exception)
    def test_syntax_suite(self):
        """Run positive and negative validation tests from syntax-tests.yaml."""
        tests_yaml = self.tests_dir / "syntax-tests.yaml"

        with tests_yaml.open("r") as f:
            tests_tree = YAMLator.load(f)

        for test_name in tests_tree.keys():
            test_tree = tests_tree.get(["", test_name])
            if test_tree.uget("skip", "n") == "y":
                continue

            input_tree = test_tree.get("input/")
            yator = input_tree if isinstance(input_tree, YAMLator) else YAMLator(input_tree)

            try:
                raw_expected = test_tree.get("expect_errors/")
            except (KeyError, AttributeError):
                raw_expected = None

            if isinstance(raw_expected, list):
                expected_substrings = raw_expected
            elif isinstance(raw_expected, str):
                expected_substrings = [raw_expected]
            else:
                expected_substrings = []

            issues = yator.validate()

            if self.show_trace:
                scan = scan_tree(yator)
                print(f"\n=== syntax-tests:{test_name} ===")
                for path, toks in scan.tokens_by_path.items():
                    directives = [t for t in toks if type(t).__name__ != "LiteralText"]
                    if directives:
                        print(f"  {path}:")
                        for d in directives:
                            print(f"    - {d}")
                for issue in issues:
                    print(f"  ISSUE: {issue}")

            if not expected_substrings:
                self.assertEqual(
                    issues,
                    [],
                    msg=f"[{test_name}] Unexpected issues: {issues}",
                )
            else:
                actual_msgs = [str(i) for i in issues]
                for needle in expected_substrings:
                    self.assertTrue(
                        any(needle in m for m in actual_msgs),
                        msg=f"[{test_name}] Expected issue matching {needle!r}, got: {actual_msgs}",
                    )

if __name__ == "__main__":
    unittest.main()