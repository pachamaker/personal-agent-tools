from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
if sys.version_info < (3, 11) or sys.platform == 'win32':
    raise unittest.SkipTest('Updater needs POSIX and Python 3.11+')
import update_harness as u


class CoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / 'New Profile'
        self.profile = u.Profile(self.home)
        self.agents = self.home / 'AGENTS.md'
        self.first = self.profile.core_path('v1.0.0')
        self.next = self.profile.core_path('v1.1.0')
        self.args = SimpleNamespace(command='init', parts=['core'], repo='example/tools',
                                    project=[self.home], secondary=None)
        self.latest = self.enterContext(patch.object(u, 'latest', return_value='v1.0.0'))
        self.fetch = self.enterContext(patch.object(u, 'fetch', side_effect=self.source))
        self.catalog = self.enterContext(patch.object(u, 'catalog', return_value=[
            dict(cwd=str(self.home), skills=[], errors=[])]))

    def source(self, repo, tag, tmp, **kwargs):
        root = tmp / 'source'
        if kwargs:
            core = root / 'integrations/codex/core'
            shutil.copytree(ROOT / 'integrations/codex/core', core)
            (core / 'context.md').write_text(tag)
        if 'roles' in self.args.parts:
            shutil.copytree(ROOT / 'integrations/codex/agents', root / 'integrations/codex/agents')
        return root, 'commit-' + tag

    def execute(self, command):
        self.args.command = command
        self.profile.run(self.args)

    def test_clean_install_and_offline_repeat(self):
        self.execute('init')
        self.assertEqual(set(u.digest(self.first)), u.CORE_FILES)
        self.assertIn(self.profile.loader('v1.0.0'), self.agents.read_bytes())
        self.execute('now')
        self.execute('auto')
        self.execute('check')
        self.assertEqual(self.fetch.call_count, 1)
        self.assertEqual(self.latest.call_count, 2)
        self.assertEqual(len(list((self.profile.base / 'backups').iterdir())), 1)

    def test_manual_rules_preserved_and_loader_backed_up(self):
        local = self.home / 'instructions/engineering.md'
        u.write(local, b'keep')
        self.agents.write_bytes(b'local rules\r\n')
        self.execute('init')
        before = self.agents.read_bytes() + b'more rules'
        self.agents.write_bytes(before)
        self.latest.return_value = 'v1.1.0'
        self.execute('now')
        self.assertEqual(self.agents.read_bytes(), before.replace(
            self.profile.loader('v1.0.0'), self.profile.loader('v1.1.0')))
        self.assertEqual(local.read_bytes(), b'keep')
        self.assertEqual((self.first / 'context.md').read_text(), 'v1.0.0')
        self.assertEqual((self.next / 'context.md').read_text(), 'v1.1.0')
        self.assertCountEqual([p.read_bytes() for p in self.profile.base.glob(
            'backups/*/original/AGENTS.md')], [b'local rules\r\n', before])

    def test_opt_in_existing_installation(self):
        self.args.parts = ['roles']
        self.execute('init')
        self.assertFalse(self.agents.exists())
        self.latest.return_value = 'v1.1.0'
        self.execute('enable-core')
        self.assertTrue(self.first.is_dir())
        self.assertFalse(self.next.exists())
        self.execute('check')
        with self.assertRaisesRegex(ValueError, 'already enabled'):
            self.execute('enable-core')

    def test_moved_tag(self):
        self.args.parts = ['roles']
        self.execute('init')
        self.fetch.side_effect = lambda *a, **kw: (self.source(*a, **kw)[0], 'another')
        with self.assertRaisesRegex(ValueError, 'tag moved'):
            self.execute('enable-core')
        self.assertFalse(self.agents.exists())

    def test_conflict_and_three_way_comparison(self):
        self.execute('init')
        self.latest.return_value = 'v1.1.0'
        edited = self.first / 'context.md'
        edited.write_text('local')
        with self.assertRaisesRegex(ValueError, 'core conflict'):
            self.execute('now')
        self.execute('compare-core')
        review, = self.profile.base.glob('compare-*')
        self.assertEqual([(review / d / 'context.md').read_text()
                          for d in ('base', 'local', 'incoming')], ['v1.0.0', 'local', 'v1.1.0'])
        self.assertEqual(edited.read_text(), 'local')
        self.assertFalse(self.next.exists())
        shutil.copyfile(review / 'base/context.md', edited)
        self.execute('now')
        self.assertTrue(self.next.exists())

    def test_foreign_loader_and_override(self):
        self.agents.write_text('<!-- harness-core:start -->')
        with self.assertRaisesRegex(ValueError, 'existing core loader'):
            self.execute('init')
        self.assertFalse(self.first.exists())
        self.agents.write_text('local')
        (self.home / 'AGENTS.override.md').write_text('override')
        with self.assertRaisesRegex(ValueError, 'override'):
            self.execute('init')
        self.assertEqual(self.agents.read_text(), 'local')

    def test_loader_edit(self):
        self.execute('init')
        self.agents.write_text('manual')
        with self.assertRaisesRegex(ValueError, 'loader conflict'):
            self.execute('auto')
        self.assertEqual(self.agents.read_text(), 'manual')

    def test_invalid_source(self):
        def incomplete(*args, **kwargs):
            root, commit = self.source(*args, **kwargs)
            (root / 'integrations/codex/core/analysis.md').unlink()
            return root, commit
        self.fetch.side_effect = incomplete
        with self.assertRaisesRegex(ValueError, 'core inventory'):
            self.execute('init')
        self.assertFalse(self.agents.exists())

    def test_link_outside_profile(self):
        other = self.home.parent / 'other'
        other.write_text('private')
        self.agents.symlink_to(other)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.execute('init')
        self.assertEqual(other.read_text(), 'private')

    def test_verification_failure_restores_pointer(self):
        self.execute('init')
        before = self.agents.read_bytes()
        self.latest.return_value = 'v1.1.0'
        self.catalog.side_effect = [self.catalog.return_value, ValueError('catalog failed')]
        with self.assertRaisesRegex(ValueError, 'catalog failed'):
            self.execute('now')
        self.assertEqual(self.agents.read_bytes(), before)
        self.assertFalse(self.next.exists())
        self.assertEqual(u.load(self.profile.state)['tag'], 'v1.0.0')

    def test_rollback_retains_target_of_concurrently_edited_loader(self):
        self.execute('init')
        self.latest.return_value = 'v1.1.0'

        def edit(project):
            if self.next.exists():
                self.agents.write_bytes(self.agents.read_bytes() + b'manual')
                raise ValueError('catalog failed')
            return self.catalog.return_value

        self.catalog.side_effect = edit
        with self.assertRaisesRegex(ValueError, 'local edits retained'):
            self.execute('now')
        self.assertIn(self.profile.loader('v1.1.0'), self.agents.read_bytes())
        self.assertTrue(self.agents.read_bytes().endswith(b'manual'))
        self.assertTrue((self.next / 'AGENTS.md').is_file())
        conflict, = self.profile.base.glob('backups/*/conflicts.json')
        self.assertCountEqual(u.load(conflict), ['AGENTS.md', 'harness-releases/core/v1.1.0'])
        self.assertEqual(u.load(self.profile.state)['tag'], 'v1.0.0')

    def test_concurrent_previous_version_edit_stops_switch(self):
        self.execute('init')
        self.latest.return_value = 'v1.1.0'

        def edit(project):
            if self.next.exists():
                (self.first / 'git.md').write_text('late change')
            return self.catalog.return_value

        self.catalog.side_effect = edit
        with self.assertRaisesRegex(ValueError, 'previous core edited'):
            self.execute('now')
        self.assertEqual((self.first / 'git.md').read_text(), 'late change')
        self.assertFalse(self.next.exists())
        self.assertIn(self.profile.loader('v1.0.0'), self.agents.read_bytes())
