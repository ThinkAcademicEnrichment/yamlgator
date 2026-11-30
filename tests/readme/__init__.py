from __future__ import annotations

import pathlib
import re
import tempfile
import unittest
from dataclasses import dataclass

from yamlgator import YAMLator
from tests import *


@dataclass
class ReadmeCase:
    name: str
    input_yaml: str
    output_yaml: str


_HEADING_RE = re.compile(r"^(#{2,4})\s+(.+?)\s*$")
_FIXTURE_RE = re.compile(r"^\*\*`([^`]+)`:\*\*\s*$")
_FENCE_START_RE = re.compile(r"^```(\w*)\s*$")


def extract_readme_cases(readme_path: pathlib.Path) -> tuple[dict[str, str], list[ReadmeCase]]:
    """Parse README.md for fixture files and **Input:** / **Output:** YAML pairs."""
    lines = readme_path.read_text(encoding="utf-8").splitlines()
    fixtures: dict[str, str] = {}
    cases: list[ReadmeCase] = []

    section = "root"
    pending_kind: str | None = None  # "fixture" | "input" | "output"
    pending_fixture_path: str | None = None
    pending_input: str | None = None

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        m_head = _HEADING_RE.match(line)
        if m_head:
            section = m_head.group(2)
            pending_kind = None
            pending_input = None
            i += 1
            continue

        m_fix = _FIXTURE_RE.match(line)
        if m_fix:
            pending_kind = "fixture"
            pending_fixture_path = m_fix.group(1)
            i += 1
            continue

        stripped = line.strip()
        if stripped in ("**Input:**", "**Input**"):
            pending_kind = "input"
            i += 1
            continue
        if stripped in ("**Output:**", "**Output**"):
            pending_kind = "output"
            i += 1
            continue

        m_fence = _FENCE_START_RE.match(line)
        if m_fence:
            lang = m_fence.group(1).lower()
            block_lines: list[str] = []
            i += 1
            while i < n and not lines[i].startswith("```"):
                block_lines.append(lines[i])
                i += 1
            body = "\n".join(block_lines) + "\n"

            if pending_kind == "fixture" and pending_fixture_path:
                fixtures[pending_fixture_path] = body
            elif pending_kind == "input" and lang == "yaml":
                pending_input = body
            elif pending_kind == "output" and lang == "yaml" and pending_input is not None:
                cases.append(ReadmeCase(name=section, input_yaml=pending_input, output_yaml=body))
                pending_input = None

            pending_kind = None
            pending_fixture_path = None
            i += 1
            continue

        i += 1

    return fixtures, cases


class TestReadmeExamples(unittest.TestCase):
    readme_path = pathlib.Path(__file__).resolve().parent.parent.parent / "README.md"

    @debug_on(Exception)
    def test_readme_yaml_examples(self):
        """Every **Input:** / **Output:** YAML pair in README.md must transform cleanly."""
        fixtures, cases = extract_readme_cases(self.readme_path)
        self.assertGreater(len(cases), 0, "No Input/Output YAML pairs found in README.md")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = pathlib.Path(tmpdir)
            for rel_path, content in fixtures.items():
                dest = tmp_root / rel_path.lstrip("./")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")

            for case in cases:
                with self.subTest(section=case.name):
                    yator = YAMLator.load(io.StringIO(case.input_yaml))
                    yator.root_dir = tmp_root
                    yator.transform()
                    expected = YAMLator.load(io.StringIO(case.output_yaml))
                    self.assertEqual(
                        yator.odict,
                        expected.odict,
                        msg=f"Mismatch in README section: {case.name}\n{yator.odict}\n{expected.odict}\n",
                    )


if __name__ == "__main__":
    unittest.main()