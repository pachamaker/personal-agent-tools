"""Integration of the release updater with the standalone hook manager."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if sys.version_info < (3, 11) or sys.platform == 'win32':
    raise unittest.SkipTest('Managed hooks need POSIX and Python 3.11+')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import manage_hooks as hooks
import update_harness as u

fetch_release = u.fetch


class ManagedHooks(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(tmp).resolve() / 'New Profile'
        self.p = u.Profile(self.home)
        self.file = self.home / 'hooks.json'
        self.before = b'{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"true"}]}]}}\n'
        self.file.write_bytes(self.before)
        self.p.config.write_bytes(b'# preserve configuration\n')
        self.args = SimpleNamespace(command='init', project=[self.home, self.p.base],
                                    parts=['core'], repo='example/tools', secondary=None)
        self.key = hooks.bundle(hooks.SOURCE)[0]
        self.latest = self.enterContext(patch.object(u, 'latest', return_value='v1.0.0'))
        self.fetch = self.enterContext(patch.object(u, 'fetch', side_effect=self.release))
        self.catalog = self.enterContext(patch.object(u, 'catalog', side_effect=self.listing))

    def release(self, repo, tag, tmp, *, core=False, with_hooks=False, **kwargs):
        root = tmp / 'source'
        if core:
            shutil.copytree(ROOT / 'integrations/codex/core', root / 'integrations/codex/core')
        if with_hooks:
            target = root / 'integrations/codex/hooks'
            shutil.copytree(hooks.SOURCE, target)
            if tag != 'v1.0.0':
                with (target / 'observe.py').open('a') as f:
                    f.write('\n# new version\n')
        return root, 'commit-' + tag

    def listing(self, cwd, hooks=False):
        if not hooks:
            return [dict(cwd=str(cwd), errors=[], skills=[])]
        config = json.loads(self.file.read_bytes())
        items = [dict(eventName=name[0].lower() + name[1:], command=item['command'],
                      source='user', sourcePath=str(self.file), handlerType='command',
                      enabled=True, timeoutSec=5, trustStatus='untrusted')
                 for name, groups in config['hooks'].items() for group in groups for item in group['hooks']]
        return [dict(cwd=str(cwd), hooks=items, warnings=[], errors=[])]

    def run_command(self, command):
        self.args.command = command
        self.p.run(self.args)

    def start(self):
        self.args.auto_hooks = self.key
        self.run_command('init')
        self.latest.return_value = 'v1.1.0'

    def snapshot(self):
        return [path.read_bytes() for path in (self.file, self.p.state, self.home / 'AGENTS.md', self.p.config)]

    def test_auto_upgrade_and_repeat(self):
        self.start()
        self.assertEqual(self.p.hooks.inspect(self.file.read_bytes())[1], self.p.hooks.command(self.key))
        old = self.file.read_bytes()
        self.run_command('auto')
        new = u.load(self.p.state)
        self.assertEqual(new['tag'], 'v1.1.0')
        self.assertNotEqual(new['hook_id'], self.key)
        config, command = self.p.hooks.inspect(self.file.read_bytes())
        self.assertEqual(config, json.loads(self.before))
        self.assertEqual(command, self.p.hooks.command(new['hook_id']))
        self.assertEqual(self.p.config.read_bytes(), b'# preserve configuration\n')
        copies = list(self.p.base.glob('backups/*/original/hooks.json'))
        self.assertCountEqual([p.read_bytes() for p in copies], [self.before, old])
        for path in copies:
            self.assertEqual((path.parents[1] / 'displaced.json').read_bytes(), path.read_bytes())
        self.run_command('now')
        self.run_command('check')
        self.run_command('auto')
        self.assertEqual(len(list(self.p.base.glob('backups/*'))), 2)
        self.assertEqual(self.fetch.call_count, 2)

    def test_legacy_profile_and_explicit_toggle(self):
        self.run_command('init')
        self.assertNotIn('hook_id', u.load(self.p.state))
        self.assertFalse(self.p.hooks.base.exists())
        self.assertNotIn('with_hooks', self.fetch.call_args.kwargs)
        self.args.accept = '0' * 64
        with self.assertRaisesRegex(ValueError, 'preview ID'):
            self.run_command('enable-hooks')
        self.assertEqual(self.file.read_bytes(), self.before)
        self.args.accept = self.key
        self.run_command('enable-hooks')
        self.assertEqual(u.load(self.p.state)['hook_id'], self.key)
        self.run_command('disable-hooks')
        self.assertEqual(json.loads(self.file.read_bytes()), json.loads(self.before))
        self.latest.return_value = 'v1.1.0'
        self.run_command('now')
        self.assertNotIn('hook_id', u.load(self.p.state))
        self.assertNotIn('with_hooks', self.fetch.call_args.kwargs)
        self.assertEqual(json.loads(self.file.read_bytes()), json.loads(self.before))

    def test_moved_tag_and_invalid_acceptance(self):
        self.args.auto_hooks = 'wrong'
        with self.assertRaisesRegex(ValueError, 'preview ID'):
            self.run_command('init')
        self.assertFalse(self.p.state.exists())
        self.args.auto_hooks = None
        self.run_command('init')
        state = self.snapshot()
        self.args.accept = self.key
        self.fetch.side_effect = lambda *a, **k: (self.home, 'different')
        with self.assertRaisesRegex(ValueError, 'tag moved'):
            self.run_command('enable-hooks')
        self.assertEqual(self.snapshot(), state)

    def test_second_project_duplicate_rolls_back_everything(self):
        self.start()
        before = self.snapshot()

        def catalog(cwd, hooks=False):
            rows = self.listing(cwd, hooks)
            if hooks and cwd == self.p.base and u.load(self.p.state)['tag'] == 'v1.1.0':
                items = rows[0]['hooks']
                items.append(dict(items[-1], source='project'))
            return rows

        self.catalog.side_effect = catalog
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.run_command('now')
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.p.core_path('v1.1.0').exists())
        self.assertFalse(self.p.pending.exists())
        self.run_command('check')

    def test_first_install_missing_or_incomplete_catalog_restores_absence(self):
        self.file.unlink()
        for result in ([], [dict(cwd=str(self.home), hooks=[], warnings=[], errors=[])],
                       [dict(cwd=str(self.home), hooks=[], warnings=['partial'], errors=[])]):
            self.catalog.side_effect = lambda cwd, hooks=False: result if hooks else self.listing(cwd)
            with self.assertRaises(ValueError):
                self.start()
            self.assertFalse(self.file.exists())
            self.assertFalse(self.p.state.exists())
            self.latest.return_value = 'v1.0.0'

    def test_manual_install_adopted_only_on_exact_match(self):
        hooks.directory(self.p.hooks.base)
        self.p.hooks.change('install', self.key)
        registered = self.file.read_bytes()
        self.start()
        self.assertEqual(self.file.read_bytes(), registered)
        self.p.hooks.change('disable')
        with self.assertRaises(ValueError):
            self.run_command('now')
        self.assertEqual(json.loads(self.file.read_bytes()), json.loads(self.before))

    def test_closed_on_inline_duplicate_modified_bundle_and_lock(self):
        self.start()
        with self.p.hooks.lock(), self.assertRaises(BlockingIOError):
            self.run_command('now')
        original = self.p.config.read_bytes()
        self.p.config.write_text('[[hooks.Stop.hooks]]\ntype="command"\ncommand='
                                 + json.dumps(self.p.hooks.command(self.key)))
        with self.assertRaises(ValueError):
            self.run_command('check')
        self.p.config.write_bytes(original)
        (self.p.hooks.base / self.key / 'observe.py').write_text('# edited')
        with self.assertRaisesRegex(ValueError, 'Installed code changed'):
            self.run_command('auto')
        self.assertEqual(u.load(self.p.state)['tag'], 'v1.0.0')

    def test_interrupted_transaction_recovered_by_check(self):
        self.start()
        before = self.snapshot()
        with patch.object(self.p, 'restore', side_effect=[None, RuntimeError('stopped')]), \
                patch.object(self.p, 'verify', side_effect=[None, ValueError('failed')]), \
                self.assertRaisesRegex(RuntimeError, 'stopped'):
            self.run_command('now')
        self.assertTrue(self.p.pending.exists())
        self.run_command('check')
        self.assertEqual(before, self.snapshot())
        self.assertFalse(self.p.pending.exists())

    def test_editor_save_during_exchange_retained(self):
        self.start()
        original = self.snapshot()
        changed = original[0] + b'\n'
        exchange = hooks.exchange

        def interleave(candidate, config):
            if candidate.name == 'displaced.json':
                config.write_bytes(changed)
            exchange(candidate, config)

        with patch.object(hooks, 'exchange', interleave), self.assertRaisesRegex(ValueError, 'Concurrent'):
            self.run_command('now')
        self.assertIn(changed, [p.read_bytes() for p in self.p.base.glob('backups/*/displaced.json')])
        self.assertEqual(self.snapshot(), original)

    def test_release_reader_accepts_hook_code_only_by_explicit_name(self):
        def read_release(name, mode='100644', size=48):
            def git(args, **kwargs):
                command = args[3]
                if command == 'ls-tree':
                    return f'{mode} blob abc\t{name}\n'.encode()
                if command == 'cat-file':
                    return str(size).encode() if '-s' in args else b'# fixture'
                return b'fake-sha'
            with tempfile.TemporaryDirectory() as td, patch.object(u.subprocess, 'check_output', side_effect=git):
                root, _ = fetch_release('example/tools', 'v1.0.0', Path(td), with_hooks=True)
                return (root / name).read_bytes()

        hook = 'integrations/codex/hooks/observe.py'
        self.assertEqual(read_release(hook), b'# fixture')
        for args in ((hook, '120000'), (hook, '100755'), (hook, '100644', 1024 * 1024 + 1),
                     ('integrations/codex/hooks/extra.py',), ('integrations/codex/agents/extra.py',)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                read_release(*args)

    def test_corrupt_release_cannot_replace_registered_code(self):
        self.start()
        before = self.snapshot()

        def invalid(*a, **k):
            root, commit = self.release(*a, **k)
            (root / 'integrations/codex/hooks/observe.py').write_text('invalid syntax :')
            return root, commit

        self.fetch.side_effect = invalid
        with self.assertRaises(SyntaxError):
            self.run_command('now')
        self.assertEqual(before, self.snapshot())
        self.run_command('check')

    def test_enable_retries_io_error_during_rollback(self):
        self.run_command('init')
        self.args.accept = self.key
        before = self.snapshot()
        exchange = hooks.exchange

        def fail_rollback(candidate, config):
            if candidate.name == 'rollback-displaced.json':
                raise OSError('temporary failure')
            exchange(candidate, config)

        with patch.object(hooks, 'exchange', fail_rollback), \
                patch.object(self.p.hooks, 'check_catalog', side_effect=ValueError('incomplete')), \
                self.assertRaises(OSError):
            self.run_command('enable-hooks')
        self.assertTrue(self.p.pending.exists())
        self.run_command('check')
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.p.pending.exists())

    def test_crash_after_swap_detects_lost_editor_race_in_either_direction(self):
        self.start()
        before = self.snapshot()
        changed = before[0] + b'\n'
        exchange = hooks.exchange
        for direction in ('displaced.json', 'rollback-displaced.json'):
            def interrupted(candidate, config):
                if candidate.name == direction:
                    config.write_bytes(changed)
                    exchange(candidate, config)
                    raise InterruptedError('power failure')
                exchange(candidate, config)

            with patch.object(hooks, 'exchange', interrupted), \
                    patch.object(self.p, 'restore', side_effect=[None, InterruptedError('crash')]), \
                    patch.object(self.p, 'verify', side_effect=[None, ValueError('failed')]), \
                    self.assertRaises(InterruptedError):
                self.run_command('now')
            if direction == 'rollback-displaced.json':
                with patch.object(hooks, 'exchange', interrupted), self.assertRaises(InterruptedError):
                    self.run_command('check')
            self.assertTrue(self.p.pending.exists())
            with self.assertRaisesRegex(ValueError, 'Concurrent'):
                self.run_command('check')
            self.assertEqual(self.snapshot(), before)
            self.assertIn(changed, [p.read_bytes() for p in self.p.base.glob('backups/*/' + direction)])
            self.run_command('check')

    def test_disable_must_observe_absence_after_last_write(self):
        self.start()
        registered = self.file.read_bytes()
        changed = registered + b'\n'
        write = u.write

        def edit(path, data):
            write(path, data)
            if path == self.p.state and 'hook_id' not in u.load(path):
                self.file.write_bytes(changed)

        with patch.object(u, 'write', edit), self.assertRaises(ValueError):
            self.run_command('disable-hooks')
        self.assertEqual(self.file.read_bytes(), changed)
        self.assertEqual(u.load(self.p.state)['hook_id'], self.key)
        with self.assertRaises(ValueError):
            self.run_command('check')
        self.file.write_bytes(registered)
        self.run_command('check')

    def test_disable_works_offline_with_removed_project(self):
        self.args.project = [self.home / 'short-lived']
        self.args.project[0].mkdir()
        self.start()
        self.args.project[0].rmdir()
        self.catalog.side_effect = AssertionError('Codex offline')
        self.run_command('disable-hooks')
        self.assertNotIn('hook_id', u.load(self.p.state))
        self.assertEqual(json.loads(self.file.read_bytes()), json.loads(self.before))

    def test_quoted_path_duplicate_and_incomplete_catalog(self):
        self.start()
        command = self.p.hooks.command(self.key)
        alias = command.replace('harness-hooks/', "harness-hooks'/'")
        rows = self.listing(self.home, True)
        for value in (alias, None, ''):
            extra = dict(rows[0]['hooks'][-1], source='project', command=value)
            modified = [dict(rows[0], hooks=rows[0]['hooks'] + [extra])]
            with self.assertRaises(ValueError):
                self.p.hooks.check_catalog(modified, self.home, self.key)

    def test_cached_bundle_must_pass_syntax_check_too(self):
        dest = self.home / 'old'
        shutil.copytree(hooks.SOURCE, dest)
        (dest / 'observe.py').write_text('syntax error :')
        key = hooks.bundle(dest)[0]
        hooks.directory(self.p.hooks.base)
        shutil.copytree(dest, self.p.hooks.base / key)
        with self.assertRaises(SyntaxError):
            self.p.hooks.change('install', key, dest)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_second_rollback_never_replaces_displaced_editor_version(self):
        self.start()
        original = self.file.read_bytes()
        changed = original + b'\n'
        attempted = []
        exchange = hooks.exchange

        def edit(candidate, config):
            if candidate.name == 'rollback-displaced.json':
                attempted.append(config.read_bytes())
                config.write_bytes(changed)
            exchange(candidate, config)

        with patch.object(hooks, 'exchange', edit), \
                patch.object(self.p, 'verify', side_effect=[None, ValueError('bad release')]), \
                self.assertRaises(ValueError):
            self.run_command('now')
        displaced, = self.p.base.glob('backups/*/rollback-displaced.json')
        self.assertEqual(displaced.read_bytes(), changed)
        self.file.write_bytes(attempted[0])
        with self.assertRaisesRegex(ValueError, 'Concurrent'):
            self.run_command('check')
        self.assertEqual(displaced.read_bytes(), changed)
        self.assertTrue(self.p.pending.exists())
        self.file.write_bytes(original)
        with self.assertRaisesRegex(ValueError, 'preserved'):
            self.run_command('check')
        self.assertFalse(self.p.pending.exists())
        self.run_command('check')
