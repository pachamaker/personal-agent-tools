import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manage_hooks as hooks


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve() / "two words' profile"
        home.mkdir()
        self.manager = hooks.Manager(home)
        self.file = self.manager.config
        hooks.directory(self.manager.base)
        self.source = home / 'source'
        shutil.copytree(hooks.SOURCE, self.source)
        self.before = b'{"description":"keep","hooks":{"Stop":[{"hooks":[{"type":"command","command":"true"}]}]}}'
        self.file.write_bytes(self.before)

    def install(self):
        return self.manager.change('install', hooks.bundle(self.source)[0], self.source)

    def test_existing_hooks_survive_upgrade_disable_restore(self):
        saved = self.install()
        first = self.file.read_bytes()
        self.assertEqual(self.install(), 'unchanged')
        self.assertEqual(len(json.loads(first)['hooks']['Stop']), 2)
        (self.source / 'observe.py').write_bytes(b'print("{}")')
        update = self.install()
        self.assertNotEqual(first, self.file.read_bytes())
        self.manager.change('restore', update)
        self.assertEqual(self.file.read_bytes(), first)
        removal = self.manager.change('disable')
        self.assertEqual(json.loads(self.file.read_bytes()), json.loads(self.before))
        self.manager.change('restore', removal)
        self.manager.change('restore', saved)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_changed_source_and_manual_edit(self):
        key = hooks.bundle(self.source)[0]
        (self.source / 'observe.py').write_bytes(b'print("{}")')
        with self.assertRaises(ValueError):
            self.manager.change('install', key, self.source)
        backup = self.install()
        data = self.file.read_bytes() + b' '
        self.file.write_bytes(data)
        with self.assertRaises(ValueError):
            self.manager.change('restore', backup)
        self.assertEqual(self.file.read_bytes(), data)

    def test_duplicate_and_invalid_configs_fail_unchanged(self):
        self.install()
        config = json.loads(self.file.read_bytes())
        config['hooks']['Stop'].append(config['hooks']['Stop'][-1])
        for raw in [hooks.encode(config), b'{', b'{"hooks":{},"hooks":{}}', b'{"hooks":null}']:
            self.file.write_bytes(raw)
            with self.assertRaises(ValueError):
                self.install()
            self.assertEqual(self.file.read_bytes(), raw)

    def test_refuse_symlink_and_tampered_bundle(self):
        target = self.manager.home / 'elsewhere'
        self.file.rename(target)
        self.file.symlink_to(target)
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(target.read_bytes(), self.before)
        self.file.unlink()
        saved = self.install()
        command = self.manager.inspect(self.file.read_bytes())[1]
        Path(shlex.split(command)[-1]).write_bytes(b'pass')
        with self.assertRaises(ValueError):
            self.install()
        self.manager.change('restore', saved)
        self.assertFalse(self.file.exists())

    def test_registered_command_isolated_and_nonblocking(self):
        self.install()
        command = self.manager.inspect(self.file.read_bytes())[1]
        for data in ['{}', 'bad input with sentinel']:
            result = subprocess.run(command, input=data, text=True, capture_output=True,
                                    cwd=self.manager.home, shell=True, check=True,
                                    env=dict(os.environ, CODEX_HOME=str(self.manager.home)))
            self.assertEqual(result.stderr, '')
            self.assertNotIn('sentinel', result.stdout)
            self.assertNotIn('decision', json.loads(result.stdout))
