"""Conservative, local evidence for a single Codex turn."""
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shlex
import stat
import subprocess
import sys
import time

import run_check


def token(value):
    if not isinstance(value, str) or not value:
        raise ValueError
    return hashlib.sha256(os.fsencode(value)).hexdigest()


def git(cwd, *args, limit=1024 * 1024, effective=False):
    # Only ls-files and remote get-url need effective user/system settings.
    if effective:
        if args[:1] != ('ls-files',) and args[:2] != ('remote', 'get-url'):
            raise ValueError
        env = os.environ.copy()
        if any(k in env for k in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR')):
            raise ValueError
        for key in list(env):
            if key.startswith('GIT_TRACE'):
                del env[key]
    else:
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='',
               GIT_TERMINAL_PROMPT='0')
    cmd = ['git', '--no-pager', '--no-replace-objects', '-c', 'core.fsmonitor=false',
           '-c', 'core.hooksPath=' + os.devnull, *args]
    deadline = time.monotonic() + 1
    data = bytearray()
    with subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while time.monotonic() < deadline and selector.select(deadline - time.monotonic()):
                    chunk = os.read(proc.stdout.fileno(), min(limit + 1 - len(data), 65536))
                    if not chunk:
                        if proc.wait(timeout=max(0, deadline - time.monotonic())):
                            raise ValueError
                        return bytes(data)
                    data.extend(chunk)
                    if len(data) > limit:
                        break
                raise ValueError
        finally:
            if proc.poll() is None:
                proc.kill()


def path_key(path):
    # Conservative on case-insensitive volumes, including not-yet-created files.
    return token(str(path).casefold())


def snapshot(cwd, protected=()):
    """Fingerprint HEAD, index and visible working files. Fail closed on incomplete input."""
    root = Path(os.fsdecode(git(cwd, 'rev-parse', '--show-toplevel').removesuffix(b'\n')))
    head = git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()
    index = git(root, 'ls-files', '--stage', '-z')
    others = git(root, 'ls-files', '-z', '--others', '--exclude-standard', effective=True)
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
        if protected and any(path_key(x) in protected for x in (path, *path.parents)):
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


def wrapped(line):
    prefix = [sys.executable, '-I', '-B', str(Path(__file__).with_name('run_check.py')), '--']
    if not line.startswith(shlex.join(prefix) + ' '):
        return []
    words = shlex.split(line)
    return words[len(prefix):] if words[:len(prefix)] == prefix and shlex.join(words) == line else []


def test_command(event, state):
    if event.get('tool_name') != 'Bash':
        return False
    line = command(event)
    if not line:
        return False
    args = wrapped(line)
    if args:
        line = shlex.join(args)
    non_tests = {'-h', '-V', '-help', '--help', '--version', '--collect-only', '--co',
                 '--fixtures', '--fixtures-per-test', '--markers', '--list', '--no-run',
                 '--dry-run', '-list', '-n', '--setup-only', '--setup-plan'}
    if any(w.split('=')[0] in non_tests or re.fullmatch(r'-[a-zA-Z]*[hV][a-zA-Z]*', w)
           for w in line.split()):
        return False
    if state.get('test'):
        return token(line) == state['test']
    return bool(re.fullmatch(
        r'(?:python3? (?:-B )?-m (?:unittest|pytest)|pytest|npm test|go test|cargo test)'
        r'(?: [a-zA-Z0-9_./:=,+-]+)*', line))


def succeeded(event):
    output = event.get('tool_response')
    if isinstance(output, str):
        args = wrapped(command(event))
        if not args:
            return False
        try:
            output = json.loads(output)
        except ValueError:
            return False
        if (not isinstance(output, dict) or set(output) != {'harness_check', 'exit_code', 'tail'}
                or output['harness_check'] != run_check.identity(args)):
            return False
    if not isinstance(output, dict):
        return False
    code = output.get('exit_code')
    return type(code) is int and code == 0 and not output.get('session_id') and not output.get('timed_out')


def github_operation(event):
    name = event.get('tool_name', '')
    for prefix in ('mcp__codex_apps__github__', 'mcp__codex_apps__github_', 'mcp__github__'):
        if name.startswith(prefix):
            return name[len(prefix):]
    return ''


def workflow(event, state, snap):
    if not state.get('ci') or not snap['clean']:
        return False
    args = event['tool_input']
    repo = args.get('repo_full_name')
    if (args.get('commit_sha') != snap['head'] or token(repo) != state['ci'][0] or
            args.get('event', 'pull_request') != 'pull_request'):
        return False
    result = event.get('tool_response')
    if not isinstance(result, dict) or result.get('isError'):
        return False
    payload = result.get('structuredContent', result)
    matches = [r for r in payload['workflow_runs'] if token(r['name']) == state['ci'][1]]
    for item in (result, payload, *matches):
        if (item.get('head_sha', snap['head']) != snap['head']
                or item.get('event', 'pull_request') != 'pull_request'):
            return False
    for run in matches:
        if run.get('status') != 'completed' or run.get('conclusion') != 'success':
            return False
        if 'head_sha' not in run:
            # The Codex GitHub app projects away head_sha/event. Only use its
            # structured, repo-bound run record on an explicitly filtered call.
            if (not event['tool_name'].startswith('mcp__codex_apps__github_')
                    or args.get('event') != 'pull_request' or 'structuredContent' not in result
                    or not all(type(run.get(k)) is int and run[k] > 0
                               for k in ('id', 'workflow_id', 'run_number'))
                    or run.get('jobs_url') != f"https://api.github.com/repos/{repo}/actions/runs/{run['id']}/jobs"):
                return False
    return bool(matches)


def child(event):
    return [token(event.get('agent_id')), token(event.get('turn_id'))]


def spawning(event):
    return (event.get('tool_name') in ('collaborationspawn_agent', 'spawn_agent') and
            event.get('tool_input', {}).get('agent_type') == 'readiness-reviewer')


def review(event, state, snap):
    if not state.get('review') or event.get('agent_type') != 'readiness-reviewer':
        return
    key = child(event)
    state.pop('reviewed', None)
    if event['hook_event_name'] == 'SubagentStart':
        pending = state.pop('spawn', None)
        state.pop('reviewer', None)
        if snap['clean'] and (not pending or pending[0] == snap['version']):
            state['reviewer'] = [key, snap['version']]
        return
    if state.pop('reviewer', None) != [key, snap['version']] or not snap['clean']:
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
    if name == 'PostToolUse' and spawning(event) and state.get('review'):
        response = event.get('tool_response')
        if isinstance(response, str):
            response = json.loads(response)
        if snap['clean'] and isinstance(response, dict) and response.get('task_name'):
            state['spawn'] = [version, time.time()]
    if name in ('SubagentStart', 'SubagentStop'):
        review(event, state, snap)
    if name in ('PreToolUse', 'PostToolUse') and test_command(event, state):
        state.pop('tested', None)
        attempt = [token(event.get('tool_use_id')), token(command(event)), version]
        if name == 'PreToolUse':
            state['attempt'] = attempt
        elif state.pop('attempt', None) == attempt and succeeded(event):
            state['tested'] = version
    if name == 'PostToolUse' and github_operation(event) == 'fetch_commit_workflow_runs':
        state.pop('green', None)
        if workflow(event, state, snap):
            state['green'] = version
    if name != 'Stop' or event.get('stop_hook_active'):
        return []
    warnings = []
    if (state['initial'] != version or state.get('test')) and state.get('tested') != version:
        warnings.append('Нет успешного теста на итоговой версии. Повторите проверку или укажите пробел.')
    if state.get('review') and (state.get('overlap') or state.get('reviewed') != version):
        warnings.append('Независимое ревью текущей версии не подтверждено.')
    if state.get('ci') and state.get('green') != version:
        warnings.append('Успех требуемого CI для текущего коммита не подтверждён.')
    return warnings
