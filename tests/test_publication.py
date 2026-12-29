import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check import ROOT, check
from build import build


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'repo'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('.git', 'dist', '__pycache__'))

    def test_archives_are_independent_and_reproducible(self):
        first = build(self.root)
        self.assertEqual(first, build(self.root))
        for archive in (self.root / 'dist').glob('*.zip'):
            with zipfile.ZipFile(archive) as z:
                self.assertIn('plugin.json', z.namelist())
                self.assertIn('LICENSE', z.namelist())
                self.assertFalse(any(p.startswith(('plugins/', '.agents/', 'integrations/')) for p in z.namelist()))
                self.assertIsNone(z.testzip())

    def test_role_missing_rejected(self):
        (self.root / 'integrations/codex/agents/readiness-reviewer.toml').unlink()
        with self.assertRaisesRegex(ValueError, 'role inventory'):
            check(self.root)

    def test_role_identity_must_match_filename(self):
        path = self.root / 'integrations/codex/agents/senior-dev-planner.toml'
        path.write_text(path.read_text().replace('senior-dev-planner', 'another-role'))
        with self.assertRaisesRegex(ValueError, 'invalid role'):
            check(self.root)

    def test_role_cannot_add_settings(self):
        path = self.root / 'integrations/codex/agents/technical-writer.toml'
        path.write_text(path.read_text() + 'model = "example"\n')
        with self.assertRaisesRegex(ValueError, 'invalid role'):
            check(self.root)

    def test_missing_reference_rejected(self):
        (self.root / 'plugins/consigliere/skills/consigliere/references/council.md').unlink()
        with self.assertRaisesRegex(ValueError, 'broken local link'):
            check(self.root)

    def test_private_data_rejected(self):
        (self.root / 'private.md').write_text('Contact: ' + 'private' + '@' + 'example.invalid')
        with self.assertRaisesRegex(ValueError, 'possible private data'):
            check(self.root)

    def test_private_markers_rejected(self):
        for value in ('ghp_' + 'X' * 36, 'github_pat_' + 'X' * 30,
                      'https://' + 'service.internal/path', 'sk-proj-' + 'a' * 24,
                      'https://' + 'user:pass' + '@' + 'example.invalid/'):
            with self.subTest(prefix=value[:4]):
                (self.root / 'example.md').write_text(value)
                with self.assertRaisesRegex(ValueError, 'possible private data'):
                    check(self.root)

    def test_private_host_boundaries(self):
        for suffix in ('internal)', 'corp?key=a', 'local#anchor', 'INTERNAL:443', 'corp./help'):
            with self.subTest(suffix=suffix):
                (self.root / 'example.md').write_text('[x]' + '(https://' + 'service.' + suffix)
                with self.assertRaisesRegex(ValueError, 'possible private data'):
                    check(self.root)
        (self.root / 'example.md').write_text('https://' + 'service.internal.example/help')
        check(self.root)

    def test_private_data_in_nested_dist_rejected(self):
        nested = self.root / 'plugins/personal-agent-kit/skills/personal-writing/dist'
        nested.mkdir()
        (nested / 'notes.md').write_text('private' + '@' + 'example.invalid')
        with self.assertRaisesRegex(ValueError, 'possible private data'):
            check(self.root)

    def test_source_only_skill_dependency_rejected(self):
        skill = self.root / 'plugins/personal-agent-kit/skills/personal-writing/SKILL.md'
        skill.write_text(skill.read_text() + '\n[notes]' + '(../../README.md)\n')
        with self.assertRaisesRegex(ValueError, 'non-portable reference'):
            check(self.root)

    def test_archived_skills_match_source_bytes(self):
        build(self.root)
        for archive in (self.root / 'dist').glob('*.zip'):
            with zipfile.ZipFile(archive) as z:
                plugin = json.loads(z.read('plugin.json'))
                package = self.root / 'plugins' / plugin['name']
                expected = {p.relative_to(package).as_posix(): p.read_bytes()
                            for p in (package / 'skills').rglob('*') if p.is_file()}
                actual = {name: z.read(name) for name in z.namelist() if name.startswith('skills/')}
                self.assertEqual(expected, actual)

    def test_marketplace_escape_rejected(self):
        path = self.root / '.agents/plugins/marketplace.json'
        data = json.loads(path.read_text())
        data['plugins'][0]['source']['path'] = '..'
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'marketplace path'):
            check(self.root)

    def test_symlink_rejected(self):
        (self.root / 'copied.md').symlink_to(self.root / 'README.md')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            check(self.root)

    def test_third_party_license_missing_rejected(self):
        (self.root / 'plugins/personal-agent-kit/skills/ui-prototype/references/LICENSE').write_text('removed')
        with self.assertRaisesRegex(ValueError, 'third-party attribution'):
            check(self.root)


if __name__ == '__main__':
    unittest.main()
