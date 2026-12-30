"""Opt-in local Codex updates from a trusted public GitHub repository (POSIX, 3.11+)."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
import plistlib
import sys
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
import urllib.request

from check_duplicates import catalog, duplicates
import manage_hooks as hooks

ADVISORS = ('alignment', 'consigliere', 'continuity', 'decision-review', 'reflection')
MARKET = 'harness-releases'
VERSION = r'[0-9]+\.[0-9]+\.[0-9]+'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def version_tuple(text):
    return tuple(map(int, text.split('.')))


def latest(repo):
    require(re.fullmatch(r'[\w-]+/[\w.-]+', repo) and '..' not in repo, 'invalid repository')
    with urllib.request.urlopen(f'https://api.github.com/repos/{repo}/releases/latest', timeout=30) as f:
        info = json.load(f)
    tag = info['tag_name']
    require(not info['draft'] and not info['prerelease'] and re.fullmatch('v' + VERSION, tag),
            'expected a stable release')
    return tag


def fetch(repo, tag, tmp, *, core=False, core_only=False, with_hooks=False):
    require(re.fullmatch(r'[\w-]+/[\w.-]+', repo) and '..' not in repo
            and re.fullmatch('v' + VERSION, tag), 'invalid release reference')
    # Read selected Git blobs without checking out or running release scripts.
    git = tmp / 'bare'
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')

    def run(*args):
        return subprocess.check_output(['git', '-C', git, *args], env=env,
                                       stderr=subprocess.DEVNULL, timeout=90)

    git.mkdir()
    run('init', '--bare', '-q')
    run('fetch', '--depth=1', f'https://github.com/{repo}.git', 'refs/tags/' + tag)
    commit = run('rev-parse', 'FETCH_HEAD^{commit}').decode().strip()
    root = tmp / 'source'
    paths = ['plugins/personal-agent-kit/skills', 'plugins/consigliere', 'integrations/codex/agents']
    if core_only:
        paths = []
    if core or core_only:
        paths.append('integrations/codex/core')
    hook_path = 'integrations/codex/hooks'
    if with_hooks:
        paths.append(hook_path)
    for row in run('ls-tree', '-r', commit, *paths).decode().splitlines():
        meta, name = row.split('\t')
        if name.startswith('plugins/consigliere/skills/wishlist/'):
            continue
        require(meta.startswith('100644 blob ') and re.fullmatch(r'[\w./-]+', name)
                and '..' not in name and not name.startswith('/'), 'unsafe source')
        p = root / name
        if with_hooks and name.startswith(hook_path + '/'):
            if name == hook_path + '/README.md':
                continue
            require(name in {hook_path + '/' + f for f in hooks.FILES}
                    and int(run('cat-file', '-s', meta.split()[2])) <= 1024 * 1024,
                    'unexpected hook source, review updater compatibility')
        else:
            require(p.name == 'LICENSE' or p.suffix in ('.md', '.yaml', '.json', '.toml'),
                    'unexpected source type')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(run('cat-file', 'blob', meta.split()[2]))
    return root, commit


def digest(path):
    require(not path.is_symlink() and path.resolve() == path, 'symlink in managed path')
    if not path.exists():
        return None
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    require(path.is_dir(), 'unexpected file type')
    return {p.name: digest(p) for p in path.iterdir()}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data if isinstance(data, bytes) else json.dumps(data).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def load(path):
    return json.loads(path.read_bytes())


CORE_FILES = {'AGENTS.md', 'analysis.md', 'context.md', 'engineering.md',
              'external-actions.md', 'git.md', 'verification.md'}
MARKER = b'harness-core:'


def core_source(root):
    source = root / 'integrations/codex/core'
    require(source.is_dir() and set(digest(source)) == CORE_FILES | {'README.md'},
            'unexpected core inventory')
    for name in CORE_FILES:
        path = source / name
        require(path.is_file() and 0 < path.stat().st_size <= 65536, 'invalid core file')
        text = path.read_text(encoding='utf-8')
        require(text.strip() and chr(0) not in text, 'invalid core content')
    return source


class Profile:
    def __init__(self, home):
        self.home = home.resolve()
        self.base = self.home / 'harness-releases'
        self.hooks = hooks.Manager(self.home)
        self.config = self.home / 'config.toml'
        self.state = self.base / 'installed.json'
        self.pending = self.base / 'pending.json'
        self.cache = self.home / 'plugins/cache' / MARKET / 'consigliere'
        self.market = self.base / 'market'
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not self.base.is_symlink(), 'unsafe state directory')

    def relative(self, path):
        return str(path.relative_to(self.home))

    def restore(self):
        if not self.pending.exists():
            return
        journal = load(self.pending)
        backup = self.base / 'backups' / journal['id']
        conflicts = []
        displaced_edit = False
        for key, before, after in reversed(journal['entries'][:journal['started']]):
            path = self.home / key
            moved = backup / 'moved' / key
            rejected = backup / 'rejected' / key
            current = digest(path)
            if path == self.hooks.config:
                # A crash can occur after exchanging files but before checking the
                # displaced bytes, in either direction. A staged file is also valid.
                expected = (None, before, after)
                previous = digest(backup / 'rollback-displaced.json')
                displaced_edit = (previous not in expected or
                                  digest(backup / 'displaced.json') not in expected)
                if previous not in expected and current != before:
                    # A second rollback must not replace the only copy of an edit.
                    conflicts.append(key)
                    continue
            if current == before:
                continue
            # A concurrent edit can leave the new pointer in AGENTS.md.
            # Keep its target until the user resolves both sides together.
            if path.parent == self.base / 'core' and 'AGENTS.md' in conflicts:
                conflicts.append(key)
                continue
            if current != after and not (current is None and moved.exists()
                                         and (key not in journal['done'] or rejected.exists())):
                conflicts.append(key)
                continue
            saved = backup / 'original' / key
            if before is not None:
                require(digest(saved) == before, 'backup mismatch')
            if path == self.hooks.config:
                data = hooks.read(path)
                if hooks.checksum(data) != after:
                    conflicts.append(key)
                    continue
                # An I/O error is retryable. Keep pending.json until recovery finishes.
                self.hooks.replace(data, saved.read_bytes() if before else None,
                                   backup / 'rollback-displaced.json')
                continue
            if current is not None and path.is_dir():
                rejected.parent.mkdir(parents=True, exist_ok=True)
                path.rename(rejected)
            elif current is not None and before is None:
                path.unlink()
            if before is not None:
                if saved.is_dir():
                    require(digest(moved) == before, 'moved directory changed')
                    moved.rename(path)
                else:
                    write(path, saved.read_bytes())
        if conflicts or displaced_edit:
            affected = set(conflicts)
            if displaced_edit:
                affected.add('hooks.json')
            write(backup / 'conflicts.json', sorted(affected))
        require('hooks.json' not in conflicts, 'Concurrent hook change. Resolve backup ' + backup.name)
        self.pending.unlink()
        require(not displaced_edit, 'Concurrent hook edit preserved. Inspect backup ' + backup.name)
        require(not conflicts, 'local edits retained, inspect backup conflicts')

    def apply(self, changes, verify):
        if not changes:
            verify()
            return
        backups = self.base / 'backups'
        backups.mkdir(mode=0o700, exist_ok=True)
        backup = Path(tempfile.mkdtemp(dir=backups, prefix=time.strftime('%Y%m%d-%H%M%S-')))
        entries = []
        for path, (before, src) in changes.items():
            key = self.relative(path)
            require(digest(path) == before, 'concurrent local change')
            if before is not None:
                saved = backup / 'original' / key
                saved.parent.mkdir(parents=True, exist_ok=True)
                if path.is_dir():
                    shutil.copytree(path, saved)
                else:
                    shutil.copy2(path, saved)
                require(digest(saved) == before, 'backup mismatch')
            entries.append((key, before, digest(src) if src else None))
        journal = dict(id=backup.name, entries=entries, started=0, done=[])
        write(backup / 'manifest.json', journal)
        write(self.pending, journal)
        try:
            for path, (before, src) in changes.items():
                require(digest(path) == before, 'concurrent local change')
                journal['started'] += 1
                write(self.pending, journal)
                if path == self.hooks.config:
                    data = hooks.read(path)
                    require(hooks.checksum(data) == before, 'concurrent hook change')
                    self.hooks.replace(data, src.read_bytes(), backup / 'displaced.json')
                elif src and src.is_file():
                    write(path, src.read_bytes())
                else:
                    if path.exists():
                        old = backup / 'moved' / self.relative(path)
                        old.parent.mkdir(parents=True, exist_ok=True)
                        path.rename(old)
                    if src:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        src.rename(path)
                journal['done'].append(self.relative(path))
                write(self.pending, journal)
            verify()
            self.pending.unlink()
        except BaseException:
            self.restore()
            raise
        print('Backup', backup.name)

    def core_path(self, tag):
        require(re.fullmatch('v' + VERSION, tag), 'invalid core tag')
        return self.base / 'core' / tag

    def loader(self, tag):
        path = self.core_path(tag) / 'AGENTS.md'
        return (f'<!-- harness-core:start -->\n'
                f'Перед работой прочитай {json.dumps(str(path), ensure_ascii=False)} и применимые '
                'инструкции из того же каталога. Относительные ссылки разрешай оттуда. '
                'При расхождении соблюдай локальные правила этого профиля и ограничения доступа.\n'
                '<!-- harness-core:end -->').encode()

    def agents(self, previous):
        path = self.home / 'AGENTS.md'
        require(digest(self.home / 'AGENTS.override.md') is None, 'global override present')
        before = digest(path)
        require(not isinstance(before, dict), 'invalid AGENTS.md')
        data = path.read_bytes() if before is not None else b''
        data.decode('utf-8')
        if previous:
            require(data.count(MARKER) == 2 and data.count(self.loader(previous)) == 1,
                    'core loader conflict in AGENTS.md')
        else:
            require(MARKER not in data, 'existing core loader')
        return path, before, data

    def verify_core(self, state):
        self.agents(state['tag'])
        require(digest(self.core_path(state['tag'])) == state['core_hashes'],
                'core conflict: keep local edits and compare with the installed tag')

    def compare_core(self, state, tmp):
        require('core' in state['parts'], 'core not enabled')
        tag = state['tag']
        current = self.core_path(tag)
        local = digest(current)
        require(isinstance(local, dict), 'missing core directory')
        incoming = latest(state['repo'])
        snapshots = {}
        for ref in dict.fromkeys((tag, incoming)):
            work = tmp / ref
            work.mkdir()
            root, commit = fetch(state['repo'], ref, work, core_only=True)
            if ref == tag:
                require(commit == state['commit'], 'installed tag moved')
            snapshots[ref] = core_source(root)
        review = Path(tempfile.mkdtemp(prefix='compare-', dir=self.base))
        for name, source in [('base', snapshots[tag]), ('incoming', snapshots[incoming])]:
            target = review / name
            target.mkdir()
            for filename in CORE_FILES:
                shutil.copyfile(source / filename, target / filename)
        require(digest(review / 'base') == state['core_hashes'], 'base mismatch')
        shutil.copytree(current, review / 'local', symlinks=True)
        require(digest(review / 'local') == local, 'concurrent core edit')
        write(review / 'loader.txt', self.loader(tag))
        print(review.name, tag, '->', incoming)

    def stage_core(self, root, state, tag, tmp, changes):
        previous = state['tag'] if 'core_hashes' in state else None
        if previous:
            self.verify_core(state)
        path, before, data = self.agents(previous)
        source = core_source(root)
        staged = tmp / 'core'
        staged.mkdir()
        for name in CORE_FILES:
            shutil.copyfile(source / name, staged / name)
        dest = self.core_path(tag)
        require(digest(dest) is None, 'occupied core destination')
        changes[dest] = None, staged
        # Publish one pointer only after all seven files are in place.
        if previous:
            data = data.replace(self.loader(previous), self.loader(tag))
        else:
            data += (b'\n\n' if data else b'') + self.loader(tag) + b'\n'
        candidate = tmp / 'AGENTS.md'
        write(candidate, data)
        changes[path] = before, candidate
        return digest(staged)

    def stage_hooks(self, root, state, tmp, changes, accept=None):
        source = root / 'integrations/codex/hooks'
        key, _ = hooks.bundle(source)
        before = hooks.read(self.hooks.config)
        _, current = self.hooks.inspect(before)
        if 'hook_id' in state:
            require(current == self.hooks.command(state['hook_id']), 'managed hooks changed')
        else:
            require(accept == key, 'Review the release and pass its hook preview ID.')
            require(not current or current == self.hooks.command(key),
                    'Different standalone hooks registered. Review before switching.')
        after = self.hooks.prepare(before, key, source)
        if after != before:
            candidate = tmp / 'hooks.json'
            write(candidate, after)
            changes[self.hooks.config] = hooks.checksum(before), candidate
        return key

    def toggle_hooks(self, state, tmp, accept):
        changes = {}
        new = state.copy()
        if accept is not None:
            require('hook_id' not in state, 'hooks already enabled')
            self.verify(state)
            root, commit = fetch(state['repo'], state['tag'], tmp, core_only=True, with_hooks=True)
            require(commit == state['commit'], 'installed tag moved')
            new['hook_id'] = self.stage_hooks(root, state, tmp, changes, accept)
        else:
            require('hook_id' in state, 'hooks not managed')
            before = hooks.read(self.hooks.config)
            config, current = self.hooks.inspect(before)
            require(current == self.hooks.command(new.pop('hook_id')), 'managed hooks changed')
            candidate = tmp / 'hooks.json'
            write(candidate, hooks.encode(config))
            changes[self.hooks.config] = hooks.checksum(before), candidate
        candidate = tmp / 'installed.json'
        write(candidate, new)
        changes[self.state] = digest(self.state), candidate

        def verify_toggle():
            require(load(self.state) == new, 'hook state changed during registration')
            if accept is not None:
                self.verify(new)
            else:
                # A missing project or offline Codex must not prevent opting out.
                require(hooks.read(self.hooks.config) == hooks.encode(config),
                        'hook configuration changed during removal')

        self.apply(changes, verify_toggle)
        return new

    def verify(self, state):
        if 'core' in state['parts']:
            self.verify_core(state)
        for key, expected in state['files'].items():
            require(digest(self.home / key) == expected, 'local changes or missing files')
        for project in state['projects']:
            cwd = Path(project)
            require(cwd.is_dir(), 'project directory unavailable')
            data = catalog(cwd)
            require(not duplicates(data, cwd), 'duplicate enabled skills')
            if 'hook_id' in state:
                self.hooks.check_catalog(catalog(cwd, hooks=True), cwd, state['hook_id'])
            active = {s['name']: s['path'] for s in data[0]['skills'] if s['enabled']}
            for name, key in state['skills'].items():
                require(active.get(name) == str(self.home / key / 'SKILL.md'), 'wrong skill source')
        if 'roles' in state['parts']:
            names = [tomllib.loads(p.read_text())['name'] for p in (self.home / 'agents').glob('*.toml')]
            require(len(names) == len(set(names)), 'duplicate role')
        if 'hook_id' in state:
            self.hooks.check_inline()
            _, command = self.hooks.inspect(hooks.read(self.hooks.config))
            require(command == self.hooks.command(state['hook_id']), 'managed hooks changed')
            self.hooks.check_bundle(command)

    def configure(self, state, tmp, changes, first=False):
        if 'advisor' not in state['parts']:
            return
        before = digest(self.config)
        original = self.config.read_bytes() if before is not None else b''
        config = tomllib.loads(original.decode())
        extra = ''
        plugin = 'consigliere@' + MARKET
        if first:
            require(MARKET not in config.get('marketplaces', {}) and plugin not in config.get('plugins', {}),
                    'marketplace already configured')
            extra += (f'\n[marketplaces.{MARKET}]\nsource_type = "local"\nsource = '
                      f'{json.dumps(str(self.market))}\n[plugins."{plugin}"]\nenabled = true\n')
        else:
            require(config['marketplaces'][MARKET]['source'] == str(self.market)
                    and config['plugins'][plugin]['enabled'], 'marketplace configuration changed')
        if state['secondary']:
            other = self.home / 'plugins/cache' / state['secondary'] / 'consigliere'
            rules = config.get('skills', {}).get('config', [])
            for version in sorted(other.glob('*')):
                if not version.is_dir() or version.is_symlink() or version.name.startswith('.'):
                    continue
                for name in ADVISORS:
                    path = str(version / 'skills' / name / 'SKILL.md')
                    matches = [r for r in rules if r.get('path') == path]
                    require(all(r.get('enabled') is False for r in matches), 'conflicting skill rule')
                    if not matches:
                        extra += f'\n[[skills.config]]\npath = {json.dumps(path)}\nenabled = false\n'
        if extra:
            result = original + extra.encode()
            tomllib.loads(result.decode())
            target = tmp / 'config.toml'
            target.write_bytes(result)
            changes[self.config] = before, target

    def layout(self, root, state, tmp):
        targets, skills = {}, {}

        def skill(src, dest, prefix=''):
            name = src.name
            require(re.fullmatch(r'[a-z0-9-]+', name) and
                    f'\nname: {name}\n' in (src / 'SKILL.md').read_text(), 'invalid skill')
            skills[prefix + name] = self.relative(dest)

        if 'kit' in state['parts']:
            for src in (root / 'plugins/personal-agent-kit/skills').iterdir():
                require(src.name.startswith('personal-') or src.name == 'ui-prototype', 'unexpected kit skill')
                dest = self.home / 'skills' / src.name
                skill(src, dest)
                targets[dest] = src
        if 'roles' in state['parts']:
            agents = root / 'integrations/codex/agents'
            require(agents.is_dir() and any(agents.glob('*.toml')), 'missing roles')
            for src in agents.glob('*.toml'):
                role = tomllib.loads(src.read_text())
                require(set(role) == {'name', 'description', 'developer_instructions'}
                        and src.stem == role['name'], 'invalid role')
                targets[self.home / 'agents' / src.name] = src
        if 'advisor' in state['parts']:
            source = root / 'plugins/consigliere'
            version = load(source / 'plugin.json')['version']
            require(re.fullmatch(VERSION, version), 'invalid plugin version')
            market = tmp / 'market'
            package = market / 'plugins/consigliere'
            cache = self.cache / version
            for name in ADVISORS:
                src = source / 'skills' / name
                skill(src, cache / 'skills' / name, 'consigliere:')
                shutil.copytree(src, package / 'skills' / name)
            shutil.copy2(source / 'LICENSE', package / 'LICENSE')
            # Only register skills. Do not inherit hooks, servers or other plugin capabilities.
            write(package / '.codex-plugin/plugin.json', dict(name='consigliere', version=version,
                  description='Consigliere', skills='./skills'))
            write(market / '.agents/plugins/marketplace.json', dict(name=MARKET, plugins=[
                dict(name='consigliere', source=dict(source='local', path='./plugins/consigliere'),
                     policy=dict(installation='AVAILABLE', authentication='ON_INSTALL'),
                     category='Productivity')]))
            shutil.copytree(package, tmp / 'cache')
            targets[self.market] = market
            targets[cache] = tmp / 'cache'
        require(targets or 'core' in state['parts'], 'empty selection')
        return targets, skills

    def install(self, state, tag, tmp, accept=None):
        first = 'tag' not in state
        old = state.get('files', {})
        options = {}
        if 'core' in state['parts']:
            options.update(core=True, core_only=set(state['parts']) == {'core'})
        if 'hook_id' in state or accept is not None:
            options['with_hooks'] = True
        root, commit = fetch(state['repo'], tag, tmp, **options)
        if tag == state.get('tag'):
            require(commit == state['commit'], 'installed tag moved')
        targets, skills = self.layout(root, state, tmp)
        files = {self.relative(p): digest(src) for p, src in targets.items()}
        changes = {}
        for key in old.keys() - files.keys():
            path = self.home / key
            require(path.parent == self.cache, 'removal requires manual review')
            current = next(p.name for p in targets if p.parent == self.cache)
            require(version_tuple(current) > version_tuple(path.name), 'plugin downgrade refused')
            changes[path] = old[key], None
        for path, src in targets.items():
            key = self.relative(path)
            before = old.get(key)
            require(digest(path) == before, 'destination occupied or modified')
            if files[key] != before:
                changes[path] = before, src
        self.configure(state, tmp, changes, first)
        new = dict(state, files=files, skills=skills, tag=tag, commit=commit)
        if 'core' in state['parts']:
            new['core_hashes'] = self.stage_core(root, state, tag, tmp, changes)
        if options.get('with_hooks'):
            new['hook_id'] = self.stage_hooks(root, state, tmp, changes, accept)
        candidate = tmp / 'installed.json'
        write(candidate, new)
        changes[self.state] = digest(self.state), candidate

        def verify_install():
            self.verify(new)
            if 'core_hashes' in state:
                require(digest(self.core_path(state['tag'])) == state['core_hashes'],
                        'previous core edited during update')
            if 'core' in new['parts']:
                self.verify_core(new)

        self.apply(changes, verify_install)
        return new

    def launch_agent(self):
        state = load(self.state)
        require(shutil.which('codex') and shutil.which('git'), 'missing codex or git')
        job = dict(Label='tools.harness.releases', RunAtLoad=True, StartInterval=300,
                   WorkingDirectory=str(self.base), ProcessType='Background',
                   ProgramArguments=[sys.executable, '-B', str(Path(__file__).resolve()), 'auto'],
                   EnvironmentVariables=dict(CODEX_HOME=str(self.home),
                       PATH=os.path.dirname(os.path.abspath(shutil.which('codex'))) + ':' +
                       os.path.dirname(os.path.abspath(shutil.which('git'))) + ':/usr/bin:/bin'),
                   StandardOutPath=str(self.base / 'activity.log'),
                   StandardErrorPath=str(self.base / 'errors.log'))
        if state['secondary']:
            job['WatchPaths'] = [str(self.home / 'plugins/cache' / state['secondary'] / 'consigliere')]
        sys.stdout.buffer.write(plistlib.dumps(job))

    def run(self, args):
        if args.command == 'launchd':
            self.launch_agent()
            return
        with (self.base / 'lock').open('a') as lock, ExitStack() as stack:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=self.base)))
            accept = getattr(args, 'auto_hooks', None) if args.command == 'init' else None
            # Same lock as the standalone installer, also during crash recovery.
            if (accept is not None or args.command in ('enable-hooks', 'disable-hooks')
                    or (self.pending.exists() and any(e[0] == 'hooks.json' for e in load(self.pending)['entries']))
                    or (self.state.exists() and 'hook_id' in load(self.state))):
                stack.enter_context(self.hooks.lock())
            self.restore()
            if args.command == 'init':
                require(not self.state.exists(), 'already initialized')
                require(not args.secondary or ('advisor' in args.parts and args.secondary != MARKET
                        and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', args.secondary)), 'invalid secondary')
                projects = [str(p.resolve(strict=True)) for p in (args.project or [Path.cwd()])]
                state = dict(repo=args.repo, parts=args.parts, projects=projects, secondary=args.secondary)
                state = self.install(state, latest(args.repo), tmp, accept)
            else:
                state = load(self.state)
                if args.command == 'compare-core':
                    self.compare_core(state, tmp)
                    return
                if args.command in ('enable-hooks', 'disable-hooks'):
                    state = self.toggle_hooks(state, tmp, args.accept if args.command == 'enable-hooks' else None)
                elif args.command == 'enable-core':
                    require('core' not in state['parts'], 'core already enabled')
                    self.verify(state)
                    state = dict(state, parts=[*state['parts'], 'core'])
                    state = self.install(state, state['tag'], tmp)
                elif args.command == 'check':
                    self.verify(state)
                else:
                    changes = {}
                    self.configure(state, tmp, changes)
                    self.apply(changes, lambda: self.verify(state))
                    stamp = self.base / 'last-check'
                    if args.command == 'auto' and stamp.exists() and time.time() - stamp.stat().st_mtime < 86400:
                        return
                    tag = latest(state['repo'])
                    if tag != state['tag']:
                        require(version_tuple(tag[1:]) > version_tuple(state['tag'][1:]),
                                'downgrade refused')
                        state = self.install(state, tag, tmp)
                    stamp.touch()
            print(state['tag'], 'OK', len(state['skills']), 'managed skills')
            if 'hook_id' in state:
                print('Registered hooks:', state['hook_id'], 'Check trust with /hooks in a new session.')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--repo', required=True, help='trusted public owner/repository')
    init.add_argument('--parts', nargs='+', choices=['kit', 'roles', 'advisor', 'core'], required=True)
    init.add_argument('--auto-hooks', metavar='ID', help='accept initial preview ID and track future hook releases')
    commands.add_parser('enable-hooks', help='track hooks from this and future stable releases').add_argument(
        '--accept', required=True, metavar='ID')
    commands.add_parser('disable-hooks')
    init.add_argument('--secondary', help='secondary marketplace ID for Consigliere')
    init.add_argument('--project', type=Path, action='append')
    for command in ('check', 'now', 'auto', 'launchd', 'enable-core', 'compare-core'):
        commands.add_parser(command)
    args = parser.parse_args()
    home = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex'))
    require(home.is_absolute(), 'absolute CODEX_HOME required')
    os.environ['CODEX_HOME'] = str(home.resolve())
    Profile(home).run(args)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Update failed:', type(error).__name__, str(error) if type(error) is ValueError else '',
              file=sys.stderr)
        raise SystemExit(1)
