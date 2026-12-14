"""The console script is agentready-tools; an unrelated PyPI package owns `agentready`."""
import re
import unittest
from pathlib import Path

from agentready_tools.cli import _parser

PACKAGE_ROOT = Path(__file__).resolve().parents[1]


class CommandNameTests(unittest.TestCase):
    def test_parser_program_name(self):
        self.assertEqual(_parser().prog, "agentready-tools")

    def test_pyproject_declares_only_agentready_tools_script(self):
        pyproject = PACKAGE_ROOT / "pyproject.toml"
        if not pyproject.exists():
            self.skipTest("pyproject.toml is not part of this checkout")
        text = pyproject.read_text(encoding="utf-8")
        section = re.search(r"(?ms)^\[project\.scripts\]\s*\n(.*?)(?=^\[|\Z)", text)
        self.assertIsNotNone(section)
        names = re.findall(r'(?m)^\s*"?([A-Za-z0-9_.-]+)"?\s*=', section.group(1))
        self.assertEqual(names, ["agentready-tools"])

    def test_package_readme_links_are_absolute(self):
        # The README is the PyPI long description; relative links break there.
        readme = PACKAGE_ROOT / "README.md"
        if not readme.exists():
            self.skipTest("README.md is not part of this checkout")
        targets = re.findall(r"\]\(([^)\s]+)\)", readme.read_text(encoding="utf-8"))
        self.assertTrue(targets)
        for target in targets:
            with self.subTest(target=target):
                self.assertRegex(target, r"^https://")


if __name__ == "__main__":
    unittest.main()
