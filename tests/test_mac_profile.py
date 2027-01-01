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
        self.assertEqual(len(names), 48)
        self.assertEqual(len(set(names)), len(names))
        spec = mac.load("agency/roles.json")
        self.assertEqual(len(spec["roles"]), 183)
        for source in [spec, *mac.load("external.json").values()]:
            self.assertRegex(source["commit"], r"^[a-f0-9]{40}$")
        roles = [p.stem for d in (mac.MAC / "roles", mac.ROOT / "integrations/codex/agents")
                 for p in d.glob("*.toml")]
        roles.extend(Path(k).stem for k in spec["roles"])
        self.assertEqual(len(set(roles)), 193)
        self.assertEqual(sum(len(it["plugins"]) for it in mac.load("external.json").values()), 11)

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

    def test_packs_partition_inventory(self):
        mac.check_registry()
        self.assertEqual(len(mac.PACKS), 12)
        self.assertEqual(set(mac.PROFILES), {"minimal","developer","founder","personal","full"})
        self.assertEqual(set(mac.PROFILES["founder"]), set(mac.PACKS)-{"community"})
        self.assertFalse(mac.selection("founder")["agency"])
        self.assertTrue(mac.selection("full")["agency"])
        self.assertEqual(mac.selection("minimal")["plugins"], [])
        self.assertEqual(mac.selection("minimal",["growth"])["skills"].count("product-page"), 1)
        self.assertNotIn("things-project",mac.selection("developer")["skills"])
        self.assertIn("things-project",mac.selection("personal")["skills"])
        self.assertEqual(len(mac.agency_spec(["design"])["roles"]), 8)

    def test_local_mod_sources(self):
        root = mac.DEVX
        market = json.loads((root/".claude-plugin/marketplace.json").read_text())
        self.assertEqual(market["name"],"toolkit-devx")
        self.assertEqual({p["name"] for p in market["plugins"]},set(mac.DEV_PLUGINS))
        self.assertNotIn("claude-kit",mac.load("external.json"))
        for item in market["plugins"]:
            src = root/item["source"]
            self.assertEqual(json.loads((src/".claude-plugin/plugin.json").read_text())["name"],item["name"])
            self.assertTrue((src/"hooks/register.test.tsx").is_file())
            self.assertTrue((src/"hooks/register.tsx").is_file())

    def test_things_only(self):
        text = (mac.SKILLS["things-project"]/"SKILL.md").read_text().lower()
        for banned in ("vault","obsidian","init-project","project kit"):
            self.assertNotIn(banned,text)
        self.assertIn("things",text)
        self.assertIn("repeat",text)

    def test_staged_personal_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            plan = mac.selection("personal")
            mac.stage_plugins(home,plan,mac.selected_markets(plan))
            src = home/"toolkit-sources/personal-agent-tools/plugins"
            self.assertTrue((src/"consigliere/skills/wishlist/SKILL.md").exists())
            self.assertFalse((src/"personal-agent-kit/skills/personal-debugging").exists())
            self.assertTrue((src/"personal-agent-kit/skills/personal-research/SKILL.md").exists())

    def test_failed_upgrade_does_not_switch(self):
        from scripts import toolkit_cli as cli
        from types import SimpleNamespace
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/".toolkit-root").touch()
            home = root/"generations/first"
            home.mkdir(parents=True)
            (home/"toolkit.json").write_text(json.dumps(mac.selection("minimal")))
            cli.point(root,"current",home)
            args = SimpleNamespace(command="update", root=root, profile=None, pack=[], agency=[],
                                   local_only=False, dry_run=False, mirrors=None)
            with patch.object(mac, "restore", side_effect=ValueError("failed")), self.assertRaises(ValueError):
                cli.run(args)
            self.assertEqual(cli.active(root),home.resolve())
