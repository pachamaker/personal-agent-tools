from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
if sys.version_info >= (3, 11) and sys.platform != 'win32':
    import update_harness as updater
else:
    raise unittest.SkipTest('Updater needs POSIX and Python 3.11+')


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.profile = updater.Profile(home)
        self.args = SimpleNamespace(command='init', parts=['advisor', 'kit', 'roles'],
                                    secondary='second', repo='example/tools', project=[home])
        self.latest = self.mock('latest', return_value='v0.5.0')
        self.fetch = self.mock('fetch', side_effect=self.release)
        self.catalog = self.mock('catalog', side_effect=self.catalog_data)
        self.ui = home / 'skills/ui-prototype/SKILL.md'

    def mock(self, name, **options):
        mock = patch.object(updater, name, **options)
        self.addCleanup(mock.stop)
        return mock.start()

    def release(self, repo, tag, tmp):
        root = tmp / 'source'
        for part in ('plugins', 'integrations/codex/agents'):
            shutil.copytree(ROOT / part, root / part)
        if tag != 'v0.5.0':
            ui = root / 'plugins/personal-agent-kit/skills/ui-prototype/SKILL.md'
            ui.write_text(ui.read_text() + '\nChanged\n')
            manifest = root / 'plugins/consigliere/plugin.json'
            updater.write(manifest, dict(updater.load(manifest), version='9.0.0'))
        return root, 'fixture'

    def catalog_data(self, project):
        state = updater.load(self.profile.state)
        skills = [dict(name=name, enabled=True, scope='user', path=str(project / key / 'SKILL.md'))
                  for name, key in state['skills'].items()]
        return [dict(cwd=str(project), skills=skills, errors=[])]

    def init(self):
        self.profile.run(self.args)
        self.args.command = 'now'

    def test_selected_components_only_and_occupied_destination(self):
        self.args.parts, self.args.secondary = ['kit'], None
        self.ui.parent.mkdir(parents=True)
        self.ui.write_text('mine')
        with self.assertRaisesRegex(ValueError, 'occupied'):
            self.init()
        self.assertEqual(self.ui.read_text(), 'mine')
        self.ui.unlink()
        self.ui.parent.rmdir()
        self.init()
        self.assertFalse(self.profile.market.exists())
        self.assertFalse(self.profile.config.exists())
        self.assertFalse((self.profile.home / 'agents').exists())

    def test_upgrade_verifies_backup_and_preserves_manual_changes(self):
        self.init()
        old = self.ui.read_bytes()
        self.latest.return_value = 'v0.6.0'
        self.profile.run(self.args)
        self.assertTrue(self.ui.read_text().endswith('Changed\n'))
        self.assertTrue((self.profile.cache / '9.0.0').is_dir())
        copies = list(self.profile.base.glob('backups/*/original/skills/ui-prototype/SKILL.md'))
        self.assertEqual([p.read_bytes() for p in copies], [old])
        self.ui.write_text('local edit')
        with self.assertRaisesRegex(ValueError, 'local changes'):
            self.profile.run(self.args)
        self.assertEqual(self.ui.read_text(), 'local edit')

    def test_duplicate_after_upgrade_rolls_back(self):
        self.init()
        old = updater.load(self.profile.state)
        self.latest.return_value = 'v0.6.0'

        def duplicate(project):
            data = self.catalog_data(project)
            if updater.load(self.profile.state)['tag'] == 'v0.6.0':
                data[0]['skills'].append(data[0]['skills'][0])
            return data

        self.catalog.side_effect = duplicate
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.profile.run(self.args)
        self.assertEqual(updater.load(self.profile.state), old)
        self.assertFalse(self.profile.pending.exists())
        self.assertFalse((self.profile.cache / '9.0.0').exists())
        self.profile.verify(old)

    def test_secondary_update_offline_and_idempotent(self):
        self.profile.config.write_text('# preserved\n')
        self.init()
        self.profile.run(self.args)
        self.args.command = 'auto'
        self.latest.reset_mock()
        secondary = self.profile.home / 'plugins/cache/second/consigliere/4.0.0/skills'
        for name in (*updater.ADVISORS, 'wishlist', 'unrelated'):
            path = secondary / name / 'SKILL.md'
            path.parent.mkdir(parents=True)
            path.write_text('unchanged')
        before = updater.digest(secondary)
        self.profile.run(self.args)
        config = self.profile.config.read_text()
        self.assertTrue(config.startswith('# preserved'))
        self.assertEqual(config.count('enabled = false'), 5)
        self.assertNotIn('wishlist', config)
        self.assertNotIn('unrelated', config)
        self.assertFalse(any(self.profile.cache.glob('*/skills/wishlist')))
        self.profile.run(self.args)
        self.assertEqual(self.profile.config.read_text(), config)
        self.assertEqual(updater.digest(secondary), before)
        self.latest.assert_not_called()

    def test_reject_downgrade(self):
        self.init()
        self.latest.return_value = 'v0.4.0'
        with self.assertRaisesRegex(ValueError, 'downgrade'):
            self.profile.run(self.args)
        self.fetch.assert_called_once()

    def test_invalid_secondary_and_symlink(self):
        self.args.secondary = '../other'
        with self.assertRaisesRegex(ValueError, 'secondary'):
            self.init()
        self.args.secondary = 'second'
        (self.profile.home / 'skills').symlink_to(self.profile.base)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.init()
        self.assertFalse(self.profile.state.exists())

    def test_external_change_before_second_write(self):
        a, b = self.profile.home / 'a', self.profile.home / 'b'
        a.write_text('old')
        b.write_text('old')
        src = self.profile.home / 'replacement'
        src.write_text('new')
        original = updater.write

        def edit(path, data):
            original(path, data)
            if path == a and data == b'new':
                b.write_text('manual')

        with patch.object(updater, 'write', side_effect=edit):
            with self.assertRaisesRegex(ValueError, 'concurrent'):
                self.profile.apply({p: (updater.digest(p), src) for p in (a, b)}, lambda: None)
        self.assertEqual(a.read_text(), 'old')
        self.assertEqual(b.read_text(), 'manual')
        self.assertFalse(self.profile.pending.exists())

    def test_rollback_preserves_user_deletion(self):
        a, b = self.profile.home / 'a', self.profile.home / 'b'
        a.write_text('old')
        b.write_text('old')
        src = self.profile.home / 'replacement'
        src.write_text('new')

        def interrupt():
            b.unlink()
            raise ValueError('failed verification')

        with self.assertRaisesRegex(ValueError, 'local edits retained'):
            self.profile.apply({p: (updater.digest(p), src) for p in (a, b)}, interrupt)
        self.assertEqual(a.read_text(), 'old')
        self.assertFalse(b.exists())
        self.assertFalse(self.profile.pending.exists())

    def test_new_release_cannot_downgrade_plugin(self):
        self.init()
        self.latest.return_value = 'v0.7.0'

        def lower(repo, tag, tmp):
            root, commit = self.release(repo, tag, tmp)
            updater.write(root / 'plugins/consigliere/plugin.json', {'version': '1.0.0'})
            return root, commit

        self.fetch.side_effect = lower
        with self.assertRaisesRegex(ValueError, 'plugin downgrade'):
            self.profile.run(self.args)
        self.profile.verify(updater.load(self.profile.state))

    def test_interrupted_rollback_resumes(self):
        path = self.profile.home / 'skills/example'
        path.mkdir(parents=True)
        (path / 'note').write_text('original')
        src = self.profile.home / 'staging'
        src.mkdir()
        (src / 'note').write_text('updated')
        rename = Path.rename

        def interrupted(source, dest):
            if 'moved' in source.parts and dest == path:
                raise InterruptedError
            return rename(source, dest)

        def fail():
            raise ValueError('failed verification')

        with patch.object(Path, 'rename', interrupted):
            with self.assertRaises(InterruptedError):
                self.profile.apply({path: (updater.digest(path), src)}, fail)
        self.assertTrue(self.profile.pending.exists())
        self.profile.restore()
        self.assertEqual((path / 'note').read_text(), 'original')
        self.assertFalse(self.profile.pending.exists())
