from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess
import unittest
from unittest.mock import patch

from scripts import audit, restore_mac as mac


class AuditTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.desktop = self.home/".codex"
        self.desktop.mkdir()
        (self.desktop/"config.toml").write_text(
            '[plugins."extra@custom"]\nenabled=true\n'
            '[plugins."old@deprecated"]\nenabled=false\n'
            '[plugins."browser@openai-bundled"]\nenabled=true\n')
        (self.desktop/"state_5.sqlite").write_bytes(b"fixture")
        (self.desktop/"sessions").mkdir()
        (self.desktop/"sessions/thread").write_text("unchanged")

    def test_inventory(self):
        project = self.home/"example"
        target = project/".codex/agents/custom.toml"
        target.parent.mkdir(parents=True)
        target.touch()
        with patch.dict(os.environ, CODEX_HOME=str(self.home/"alternate")):
            result = audit.inspect(self.home, "founder", [project])
        self.assertIn("extra: example/.codex/agents/custom.toml", result)
        self.assertIn("extra: desktop/plugins/extra@custom", result)
        self.assertTrue(any(x.startswith("profile:") for x in result))
        self.assertFalse(any("browser@" in x or "old@" in x for x in result))
        self.assertIn("missing: skills/surprise-me/SKILL.md", result)
        self.assertTrue(target.exists())

    def test_protect_desktop(self):
        alias = self.home/"managed"
        alias.mkdir()
        (alias/"generations").symlink_to(self.desktop)
        for root in (self.desktop, self.desktop/"nested", alias):
            for cmd in ("install", "update", "rollback", "backup"):
                proc = subprocess.run([mac.ROOT/"toolkit","--root",root,cmd],
                                      env=dict(os.environ, HOME=str(self.home)),
                                      capture_output=True, text=True)
                self.assertNotEqual(proc.returncode,0)
                self.assertIn("Desktop profile protected",proc.stderr)
        self.assertEqual((self.desktop/"state_5.sqlite").read_bytes(), b"fixture")
        self.assertEqual((self.desktop/"sessions/thread").read_text(), "unchanged")
        self.assertFalse((self.desktop/"nested").exists())

    def test_selection(self):
        for name, pack in (("feature-contract","engineering"),("change-impact-review","quality"),
                           ("surprise-me","personal")):
            self.assertIn(name, mac.selection("minimal",[pack])["skills"])
            self.assertNotIn(name, mac.selection("minimal")["skills"])
        for name in ("verification-before-completion","systematic-debugging"):
            self.assertNotIn(name, mac.SKILLS)
        self.assertEqual(len(mac.load("cloud.json")["engineering-suite-grill-me"]["sha256"]),5)
