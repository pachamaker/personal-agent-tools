"""Install reviewed hooks or prepare a registration for the harness updater."""
import argparse
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile
import tomllib

SOURCE = Path(__file__).resolve().parents[1] / 'integrations/codex/hooks'
FILES = ('evidence.py', 'guards.py', 'harness_privacy.py', 'observe.py', 'run_check.py')
EVENTS = ('UserPromptSubmit', 'PreToolUse', 'PostToolUse', 'SubagentStart', 'SubagentStop', 'Stop')


def require(ok, message='Unexpected hooks configuration. No changes applied.'):
    if not ok:
        raise ValueError(message)


def unique(items):
    result = dict(items)
    require(len(items) == len(result), 'Duplicate JSON key.')
    return result


def read(path):
    require(not path.is_symlink() and path.resolve() == path, 'Unsafe path.')
    if not path.exists():
        return None
    require(path.is_file())
    return path.read_bytes()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def exchange(left, right):
    """Atomically keep the exact displaced inode, including concurrent edits."""
    libc = ctypes.CDLL(None, use_errno=True)
    paths = (os.fsencode(left), os.fsencode(right))
    if sys.platform == 'darwin':
        result = libc.renamex_np(*paths, 2)  # RENAME_SWAP
    elif sys.platform == 'linux' and hasattr(libc, 'renameat2'):
        result = libc.renameat2(-100, paths[0], -100, paths[1], 2)  # AT_FDCWD, RENAME_EXCHANGE
    else:
        raise ValueError('Atomic exchange unavailable. Configuration unchanged.')
    if result:
        raise OSError(ctypes.get_errno(), 'Atomic exchange failed.')


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()


def references_bundle(command):
    if 'harness-hooks/' in command.casefold():
        return True
    try:
        # Adjacent quoted fragments can spell the very same path.
        return any('harness-hooks/' in part.casefold() for part in shlex.split(command))
    except ValueError:
        return 'harness-hooks' in command.casefold()


def bundle(source, names=FILES):
    files = {name: read(source / name) for name in names}
    require(all(files.values()), 'Incomplete hook bundle.')
    sums = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    key = hashlib.sha256(encode(dict(files=sums, events=EVENTS))).hexdigest()
    return key, files


def directory(path):
    require(path.resolve() == path and not path.is_symlink(), 'Unsafe directory.')
    path.mkdir(mode=0o700, exist_ok=True)
    require(path.is_dir() and path.stat().st_uid == os.getuid() and path.stat().st_mode & 0o077 == 0,
            'Hooks directory must be private.')


class Manager:
    def __init__(self, home):
        self.home = home.resolve()
        self.config = self.home / 'hooks.json'
        self.base = self.home / 'harness-hooks'

    @contextmanager
    def lock(self):
        directory(self.base)
        fd = os.open(self.base / 'lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def command(self, key):
        require(re.fullmatch('[a-f0-9]{64}', key), 'Invalid hook ID.')
        return shlex.join([sys.executable, '-I', '-B', str(self.base / key / 'observe.py')])

    def inspect(self, data):
        config = json.loads(data, object_pairs_hook=unique) if data is not None else {}
        require(isinstance(config, dict))
        hooks = config.setdefault('hooks', {})
        require(isinstance(hooks, dict))
        managed = {}
        for event, groups in list(hooks.items()):
            require(isinstance(groups, list))
            for group in groups[:]:
                require(isinstance(group, dict) and isinstance(group.get('hooks'), list))
                for item in group['hooks']:
                    require(isinstance(item, dict))
                    command = item.get('command', '')
                    require(isinstance(command, str))
                    if not references_bundle(command):
                        continue
                    args = shlex.split(command)
                    key = Path(args[-1]).parent.name
                    require(event in EVENTS and event not in managed and
                            re.fullmatch('[a-f0-9]{64}', key) and
                            command == self.command(key) and
                            group == registration(command), 'Modified or duplicate hook.')
                    managed[event] = command
                    groups.remove(group)
            if not groups and event in managed:
                del hooks[event]
        if managed:
            require(set(managed) == set(EVENTS) and len(set(managed.values())) == 1,
                    'Incomplete or conflicting installation.')
        return config, managed.get('Stop')

    def check_bundle(self, command):
        if command:
            dest = Path(shlex.split(command)[-1]).parent
            names = sorted(p.name for p in dest.iterdir())
            require(dest.resolve() == dest and 'observe.py' in names and
                    all(re.fullmatch(r'[a-z_]+\.py', name) for name in names) and
                    bundle(dest, names)[0] == dest.name,
                    'Installed code changed. Inspect it before enabling.')

    def check_inline(self):
        inline = tomllib.loads((read(self.home / 'config.toml') or b'').decode()).get('hooks', {})
        for groups in inline.values():
            if isinstance(groups, list):
                for group in groups:
                    for item in group.get('hooks', []):
                        require(not references_bundle(item.get('command', '')), 'Also registered in config.toml.')
        require('harness-hooks/' not in str(inline).casefold(), 'Also registered in config.toml.')

    def save(self, before, after):
        if before == after:
            return 'unchanged'
        folder = Path(tempfile.mkdtemp(dir=self.base, prefix='backup-'))
        if before is not None:
            atomic(folder / 'original.json', before)
        atomic(folder / 'manifest.json', encode({
            'before': checksum(before), 'after': checksum(after)}))
        self.replace(before, after, folder / 'displaced.json')
        if self.inspect(after)[1]:
            try:
                self.check_inline()
            except (OSError, ValueError) as exc:
                raise ValueError('Configuration written. Check config.toml and ' + folder.name) from exc
        return folder.name

    def replace(self, before, after, displaced):
        """Keep the exact displaced file in the caller's private backup."""
        if after is not None:
            atomic(displaced, after)
        conflict = 'Concurrent change. Inspect ' + displaced.parent.name + ' before retrying.'
        require(read(self.config) == before, conflict)
        if before is None:
            # Never replace a file created since the check.
            os.link(displaced, self.config)
            displaced.unlink()
        else:
            if after is None:
                self.config.rename(displaced)
            else:
                exchange(displaced, self.config)
            # Do not overwrite another edit with an automatic rollback.
            require(read(displaced) == before, conflict)
        require(read(self.config) == after, conflict)

    def prepare(self, before, value, source):
        """Store immutable code first. Only the caller may switch hooks.json."""
        config, current = self.inspect(before)
        key, files = bundle(source)
        require(key == value, 'Review the source and pass the current preview ID.')
        self.check_inline()
        self.check_bundle(current)
        command = self.command(key)
        dest = self.base / key
        for name, data in files.items():
            compile(data, name, 'exec', dont_inherit=True)
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=self.base) as tmp:
                staged = Path(tmp) / 'bundle'
                directory(staged)
                for name, data in files.items():
                    atomic(staged / name, data)
                staged.rename(dest)
        self.check_bundle(command)
        if current == command:
            return before
        for event in EVENTS:
            config['hooks'].setdefault(event, []).append(registration(command))
        return encode(config)

    def check_catalog(self, rows, cwd, key):
        require(isinstance(rows, list) and len(rows) == 1, 'Missing hooks/list response.')
        row = rows[0]
        require(row['cwd'] == str(cwd) and row['errors'] == [] and row['warnings'] == [],
                'Incomplete hooks/list response.')
        expected = {name[0].lower() + name[1:] for name in EVENTS}
        for item in row['hooks']:
            command = item.get('command')
            if item['handlerType'] == 'command':
                require(isinstance(command, str) and command.strip(), 'Missing hook command in Codex.')
            if not command or not references_bundle(command):
                continue
            require(item['eventName'] in expected and command == self.command(key)
                    and item['handlerType'] == 'command' and item['enabled'] is True
                    and item['source'] == 'user' and item['sourcePath'] == str(self.config)
                    and item['timeoutSec'] == 5 and not item.get('matcher') and not item.get('async'),
                    'Duplicate or conflicting hook in Codex.')
            expected.remove(item['eventName'])
        require(not expected, 'Missing harness hook in Codex.')

    def change(self, action, value=None, source=SOURCE):
        before = read(self.config)
        config, current = self.inspect(before)
        if action == 'status':
            self.check_inline()
            self.check_bundle(current)
            return 'registered' if current else 'disabled'
        if action == 'restore':
            require(re.fullmatch(r'backup-[a-zA-Z0-9_-]+', value or ''))
            folder = self.base / value
            info = json.loads(read(folder / 'manifest.json') or b'{}')
            target = read(folder / 'original.json')
            require(info.get('before', '') == checksum(target) and info.get('after', '') == checksum(before),
                    'Backup mismatch or subsequent edit. Restore cancelled.')
            wanted = self.inspect(target)[1]
            if wanted:
                self.check_inline()
                self.check_bundle(wanted)
            return self.save(before, target)
        if action == 'disable':
            if not current:
                return 'unchanged'
        elif action == 'install':
            return self.save(before, self.prepare(before, value, source))
        else:
            raise ValueError('Unknown action.')
        return self.save(before, encode(config))


def registration(command):
    return {'hooks': [{'type': 'command', 'command': command, 'timeout': 5}]}


def checksum(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('status', 'preview', 'disable'):
        sub.add_parser(action)
    sub.add_parser('test-command').add_argument('command', nargs=argparse.REMAINDER)
    sub.add_parser('install').add_argument('--accept', required=True)
    sub.add_parser('restore').add_argument('backup')
    args = parser.parse_args()
    if args.action == 'preview':
        print('Files:', *FILES)
        print('Events:', *EVENTS)
        print('ID:', bundle(SOURCE)[0])
        return
    home = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex'))
    require(home.is_absolute() and home.is_dir(), 'Use an existing absolute CODEX_HOME.')
    manager = Manager(home)
    if args.action == 'test-command':
        command = manager.inspect(read(manager.config))[1]
        require(command and args.command[:1] == ['--'] and len(args.command) > 1,
                'Install hooks and specify -- PROGRAM [ARGS].')
        manager.check_bundle(command)
        runner = Path(shlex.split(command)[-1]).with_name('run_check.py')
        require(runner.is_file(), 'Update hooks before using test-command.')
        print(shlex.join([sys.executable, '-I', '-B', str(runner), '--', *args.command[1:]]))
        return
    if args.action == 'status':
        print(manager.change('status'))
        return
    with manager.lock():
        print(manager.change(args.action, getattr(args, 'accept', None) or getattr(args, 'backup', None)))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, TypeError, IndexError, SyntaxError) as error:
        sys.exit(str(error) if type(error) is ValueError else 'Invalid configuration or file access failure.')
