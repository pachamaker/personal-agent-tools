import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts import restore_mac as mac


class MacProfileTest(unittest.TestCase):
    def test_inventory(self):
        names = [p.parent.name for folder in (mac.ROOT / "plugins", mac.MAC / "skills",
                                              mac.MAC / "morning-digest/skills")
                 for p in folder.rglob("SKILL.md")]
        self.assertEqual(len(names), 45)
        self.assertEqual(len(set(names)), len(names))
        spec = mac.load("agency/roles.json")
        self.assertEqual(len(spec["roles"]), 183)
        for source in [spec, *mac.load("external.json").values()]:
            self.assertRegex(source["commit"], r"^[a-f0-9]{40}$")
        roles = [p.stem for d in (mac.MAC / "roles", mac.ROOT / "integrations/codex/agents")
                 for p in d.glob("*.toml")]
        roles.extend(Path(k).stem for k in spec["roles"])
        self.assertEqual(len(set(roles)), 193)
        self.assertEqual(sum(len(it["plugins"]) for it in mac.load("external.json").values()), 14)

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.toml"
            config.write_text("# existing")
            with self.assertRaises(FileExistsError):
                mac.restore(Path(tmp), False, None)
            self.assertEqual(config.read_text(), "# existing")

    def test_conversion_and_modified_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "role.md"
            src.write_text("---\nname: example\n---\nUse Claude")
            digest = hashlib.sha256(b"Use Codex").hexdigest()
            spec = {"roles": {"role.md": ["example", "description", digest]}}
            name, content = next(mac.agency_files(src.parent, spec))
            self.assertEqual(name, "role.toml")
            self.assertIn("Use Codex", content)
            src.write_text("---\nname: example\n---\nChanged")
            with self.assertRaises(ValueError):
                list(mac.agency_files(src.parent, spec))

    def test_bundled_roles_and_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            mac.write_roles(Path(tmp))
            self.assertEqual(len(list((Path(tmp) / "agents").glob("*.toml"))), 10)
        for path in (mac.MAC / "skills").glob("*/SKILL.md"):
            self.assertIn("name: " + path.parent.name + "\n", path.read_text())
        self.assertEqual(json.loads((mac.MAC / "morning-digest/plugin.json").read_text())["name"], "morning-digest")

    def test_optional_guards(self):
        from integrations.mac.guards import denial
        self.assertTrue(denial(dict(tool_name="mcp__things__add", tool_input={"items":[{"repeat":0}]})))
        self.assertTrue(denial(dict(tool_name="mcp__obsidian__vault_delete")))
        for path in ("../Inbox/a", "/Inbox/a", "Inbox/../b", "Other/a"):
            self.assertTrue(denial(dict(tool_name="mcp__obsidian__vault_write", tool_input={"path":path})))
        self.assertIsNone(denial(dict(tool_name="mcp__obsidian__vault_write", tool_input={"path":"Inbox/a"})))
