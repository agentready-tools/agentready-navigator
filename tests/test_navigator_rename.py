"""Rename and compatibility checks. No network."""
import io
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import agentready_gateway
import agentready_navigator
from agentready_gateway.recommend import REFERENCE

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "agentready-navigator"
SKILL = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
# Progressive disclosure: detailed rules live in references/*.md.
SKILL_ALL = SKILL + "".join(p.read_text(encoding="utf-8") for p in sorted((SKILL_DIR / "references").glob("*.md")))


class NavigatorRenameTest(unittest.TestCase):
    def test_canonical_skill_folder_and_frontmatter(self):
        self.assertTrue((SKILL_DIR / "SKILL.md").is_file())
        self.assertTrue((SKILL_DIR / "references" / "tasks.json").is_file())
        self.assertTrue((SKILL_DIR / "scripts" / "get-route.mjs").is_file())
        self.assertFalse((ROOT / "skills" / "agentready-gateway").exists())
        self.assertRegex(SKILL, r"(?m)^name:\s*agentready-navigator\s*$")
        self.assertIn("# AgentReady Navigator", SKILL)
        self.assertNotRegex(SKILL, r"(?m)^name:\s*agentready-gateway\s*$")

    def test_recommend_references_new_skill_folder(self):
        self.assertEqual(REFERENCE, SKILL_DIR / "references")
        self.assertTrue((REFERENCE / "playbooks.json").is_file())

    def test_python_module_name_preserved_and_alias_delegates(self):
        self.assertEqual(agentready_navigator.__version__, agentready_gateway.__version__)
        self.assertEqual(agentready_gateway.__version__, "0.5.1")
        from agentready_navigator.__main__ import main as alias_main
        from agentready_gateway.__main__ import main as original_main
        self.assertIs(alias_main, original_main)
        with patch("agentready_gateway.__main__.load_index", side_effect=AssertionError("network")):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(alias_main(["discover", "--existing-tool"]), 0)
        self.assertIn("use-existing-tool", out.getvalue())

    def test_skill_does_not_treat_cli_as_semantic_classifier(self):
        self.assertIn("not a semantic classifier", SKILL_ALL)
        self.assertIn("hard requirement", SKILL_ALL.lower().replace("hard-requirement", "hard requirement"))
        self.assertIn("Unknown authentication is not keyless", SKILL)
        self.assertIn("CDP is not native Playwright", SKILL_ALL)

    def test_user_agents_consistent(self):
        # 0.4.6: one User-Agent for every network path (Node helpers and Python CLI).
        ua = "AgentReadyNavigator/0.5.1"
        files = [SKILL_DIR / "scripts" / "get-route.mjs", SKILL_DIR / "scripts" / "search.mjs",
                 ROOT / "agentready_gateway" / "__main__.py"]
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assertIn(ua, text, f.name)
            self.assertNotIn("AgentReadyGateway/", text, f.name)
            self.assertEqual(len(set(re.findall(r"AgentReady[A-Za-z]+/\d+(?:\.\d+)*", text))), 1, f.name)
