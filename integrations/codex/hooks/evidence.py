"""Conservative, local evidence for a single Codex turn."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess


def token(value):
    if not isinstance(value, str) or not value:
        raise ValueError
    return hashlib.sha256(os.fsencode(value)).hexdigest()


def git(cwd, *args, limit=1024 * 1024):
    # No shell, external diff, fsmonitor, network transports or lazy object downloads.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    result = subprocess.run(['git', '--no-replace-objects', '-c', 'core.fsmonitor=false', *args],
                            cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=1, check=True)
    if len(result.stdout) > limit:
        raise ValueError
    return result.stdout


def snapshot(cwd, protected=()):
    """Fingerprint HEAD, index and visible working files. Fail closed on incomplete input."""
    root = Path(os.fsdecode(git(cwd, 'rev-parse', '--show-toplevel').removesuffix(b'\n')))
    head = git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()
    index = git(root, 'ls-files', '--stage', '-z')
    others = git(root, 'ls-files', '-z', '--others', '--exclude-standard')
    files = {}
    for entry in index.split(b'\0')[:-1]:
        fields, path = entry.split(b'\t', 1)
        mode, oid, stage = fields.split()
        if stage != b'0' or mode not in (b'100644', b'100755'):
            raise ValueError
        files[path] = mode, oid
    for path in others.split(b'\0')[:-1]:
        files[path] = None, None
    if len(files) > 4000:
        raise ValueError
    fingerprint = hashlib.sha256(head.encode() + index + others)
    selected = hashlib.sha256()
    budget = 32 * 1024 * 1024
    clean = not others and not git(root, 'diff-index', '--cached', '--name-only', '-z', head)
    for name, (mode, oid) in files.items():
        path = root / os.fsdecode(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            fingerprint.update(b'-')
            clean = False
            continue
        if protected and any(token(str(x)) in protected for x in (path, *path.parents)):
            selected.update(name + b'\0' + str((mode, oid, info.st_size, info.st_mtime_ns, info.st_ctime_ns)).encode())
        if not stat.S_ISREG(info.st_mode) or path.resolve() != path:
            raise ValueError
        # Do not read common local credential files, even in a misconfigured Git index.
        if path.name == '.env' or path.name.startswith('.env.') or path.suffix in ('.key', '.pem'):
            fingerprint.update(token(str((info.st_size, info.st_mtime_ns, info.st_ctime_ns))).encode())
            clean = False
            continue
        budget -= info.st_size
        if budget < 0:
            raise ValueError
        with path.open('rb') as f:
            data = f.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError
        executable = bool(info.st_mode & stat.S_IXUSR)
        fingerprint.update(b'x' if executable else b'f')
        fingerprint.update(hashlib.sha256(data).digest())
        if clean:
            blob = hashlib.new('sha1' if len(oid) == 40 else 'sha256')
            blob.update(b'blob %d\0' % len(data))
            blob.update(data)
            clean = blob.hexdigest().encode() == oid and executable == (mode == b'100755')
    if head != git(root, 'rev-parse', '--verify', 'HEAD').decode().strip():
        raise ValueError
    return {'version': fingerprint.hexdigest(), 'head': head, 'clean': clean,
            'protected': selected.hexdigest()}


def command(event):
    return event.get('tool_input', {}).get('command', '')


def test_command(event, state):
    if event.get('tool_name') != 'Bash':
        return False
    line = command(event)
    if not line:
        return False
    if state.get('test'):
        return token(line) == state['test']
    return bool(re.fullmatch(
        r'(?:python3? (?:-B )?-m (?:unittest|pytest)|pytest|npm test|go test|cargo test)'
        r'(?: [a-zA-Z0-9_./:=,+-]+)*', line))


def succeeded(output):
    if not isinstance(output, dict):
        return False
    code = output.get('exit_code')
    return type(code) is int and code == 0 and not output.get('session_id') and not output.get('timed_out')


def workflow(event, state, snap):
    if not state.get('ci') or not snap['clean']:
        return False
    args = event['tool_input']
    if (args.get('commit_sha') != snap['head'] or
            token(args.get('repo_full_name')) != state['ci'][0] or
            args.get('event', 'pull_request') != 'pull_request'):
        return False
    result = event.get('tool_response')
    if not isinstance(result, dict) or result.get('isError'):
        return False
    payload = result.get('structuredContent') or result
    matches = [r for r in payload['workflow_runs'] if token(r['name']) == state['ci'][1]]
    return bool(matches) and all(
        r.get('head_sha', snap['head']) == snap['head'] and r['status'] == 'completed'
        and r.get('conclusion') == 'success' for r in matches)


def review(event, state, snap):
    if not state.get('review') or event.get('agent_type') != 'readiness-reviewer':
        return
    key = token(event.get('agent_id'))
    state.pop('reviewed', None)
    if event['hook_event_name'] == 'SubagentStart':
        state['reviewer'] = [key, snap['version']]
        return
    if state.pop('reviewer', None) != [key, snap['version']]:
        return
    try:
        verdict = json.loads(event['last_assistant_message'].strip().splitlines()[-1])
    except (ValueError, KeyError, AttributeError, IndexError):
        return
    if verdict == {'revision': snap['head'], 'status': 'ready', 'blocking_findings': 0} and (
            type(verdict['blocking_findings']) is int):
        state['reviewed'] = snap['version']


def record(event, state, snap):
    name = event['hook_event_name']
    version = snap['version']
    if name in ('SubagentStart', 'SubagentStop'):
        review(event, state, snap)
    if name in ('PreToolUse', 'PostToolUse') and test_command(event, state):
        state.pop('tested', None)
        attempt = [token(event.get('tool_use_id')), token(command(event)), version]
        if name == 'PreToolUse':
            state['attempt'] = attempt
        elif state.pop('attempt', None) == attempt and succeeded(event.get('tool_response')):
            state['tested'] = version
    if (name == 'PostToolUse' and event.get('tool_name') in
            ('mcp__github__fetch_commit_workflow_runs', 'mcp__codex_apps__github_fetch_commit_workflow_runs')):
        state.pop('green', None)
        if workflow(event, state, snap):
            state['green'] = version
    if name != 'Stop' or event.get('stop_hook_active'):
        return []
    warnings = []
    if (state['initial'] != version or state.get('test')) and state.get('tested') != version:
        warnings.append('Нет успешного теста на итоговой версии. Повторите проверку или укажите пробел.')
    if state.get('review') and state.get('reviewed') != version:
        warnings.append('Независимое ревью текущей версии не подтверждено.')
    if state.get('ci') and state.get('green') != version:
        warnings.append('Успех требуемого CI для текущего коммита не подтверждён.')
    return warnings
