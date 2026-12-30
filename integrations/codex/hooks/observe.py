"""Local Codex command hook. An observation can never approve or reject a call."""
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence
import guards

MAX_EVENT = 2 * 1024 * 1024
BASE = Path(__file__).resolve().parent.parent / 'turns'
PREFIX = 'harness: '


def policy(line, cwd):
    opts = json.loads(line[len(PREFIX):])
    if not isinstance(opts, dict) or set(opts) - guards.SETTINGS - {'review', 'test', 'ci'}:
        raise ValueError
    if type(opts.get('review', False)) is not bool:
        raise ValueError
    state = {'review': opts.get('review', False)}
    if 'test' in opts:
        state['test'] = evidence.token(opts['test'])
    if 'ci' in opts:
        ci = opts['ci']
        state['ci'] = [evidence.token(ci['repo']), evidence.token(ci['workflow'])]
    state.update(guards.settings(opts, cwd))
    return state


def save(path, state):
    with tempfile.NamedTemporaryFile('w', dir=BASE, delete=False) as f:
        json.dump(state, f)
    os.replace(f.name, path)


def process(event, path, lock):
    name = event['hook_event_name']
    cwd = Path(event['cwd']).resolve(strict=True)
    if name == 'UserPromptSubmit':
        path.unlink(missing_ok=True)
        for old in BASE.iterdir():
            try:
                if (old.suffix in ('.json', '.lock') and not old.is_symlink()
                        and time.time() - old.stat().st_mtime > 86400):
                    old.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
        state = policy(event['prompt'].splitlines()[0], cwd)
        try:
            initial = evidence.snapshot(cwd, state['protected'])
            state['initial'] = initial['version']
            state['protected_initial'] = initial['protected']
        except Exception:
            state['initial'] = None
        save(path, state)
        return [] if state['initial'] else ['Снимок Git недоступен. Действуют только предупреждения о границах.']
    if not path.exists():
        return []
    if path.is_symlink():
        raise ValueError
    state = json.loads(path.read_bytes())
    if name == 'PreToolUse':
        messages = guards.before(event, state, cwd)
    else:
        messages = []
    is_test = name in ('PreToolUse', 'PostToolUse') and evidence.test_command(event, state)
    is_ci = name == 'PostToolUse' and evidence.github_operation(event) == 'fetch_commit_workflow_runs'
    is_review = (name in ('SubagentStart', 'SubagentStop') and
                 event.get('agent_type') == 'readiness-reviewer')
    if name in ('PreToolUse', 'PostToolUse') and evidence.spawning(event) and state.get('review'):
        is_review = True
        if 'reviewer' in state or 'spawn' in state:
            state['overlap'] = True
        state.pop('spawn', None)
        state.pop('reviewer', None)
    # Invalidate evidence before parsing potentially incomplete results.
    if is_test:
        state.pop('tested', None)
    if is_ci:
        state.pop('green', None)
    if is_review:
        state.pop('reviewed', None)
        if name == 'SubagentStart' and 'reviewer' in state:
            state['overlap'] = True
    try:
        if state['initial'] and (is_test or is_ci or is_review or name == 'Stop'):
            snap = evidence.snapshot(cwd, state['protected'])
            messages.extend(evidence.record(event, state, snap))
            if name == 'Stop' and state['protected_initial'] != snap['protected']:
                messages.append('Изменились файлы в защищённой области. Сверьте изменения с поручением.')
            if name == 'Stop' and not state['allow_file_changes'] and state['initial'] != snap['version']:
                messages.append('В режиме чтения изменилось состояние Git. Уточните источник изменений.')
        return messages
    finally:
        if name == 'Stop':
            if 'spawn' in state:
                # The client exposes no parent ID on a delayed SubagentStart.
                # A single bit disables guessing in this session and directory.
                os.ftruncate(lock.fileno(), 1)
            path.unlink(missing_ok=True)
        elif is_test or is_ci or is_review:
            save(path, state)


def route(event, scope, path):
    """Only a successful parent spawn can claim a different child turn."""
    name = event['hook_event_name']
    if (name not in ('SubagentStart', 'SubagentStop') or
            event.get('agent_type') != 'readiness-reviewer'):
        return path
    key = evidence.child(event)
    candidates = []
    for candidate in BASE.glob(scope + '-*.json'):
        if candidate.is_symlink():
            raise ValueError
        state = json.loads(candidate.read_bytes())
        if not state.get('review'):
            continue
        if name == 'SubagentStop':
            if state.get('reviewer', [None])[0] == key:
                candidates.append((candidate, state))
        elif candidate == path or ('spawn' in state and 0 <= time.time() - state['spawn'][1] < 30):
            candidates.append((candidate, state))
    if len(candidates) == 1:
        return candidates[0][0]
    # Do not let a later event resolve an already ambiguous assignment.
    if name == 'SubagentStart':
        for candidate, state in candidates:
            state.pop('spawn', None)
            state.pop('reviewed', None)
            save(candidate, state)
    return None


def observe(event):
    name = event.get('hook_event_name')
    if not name or (name == 'UserPromptSubmit' and not event.get('prompt', '').startswith(PREFIX)):
        return []
    scope = evidence.token(evidence.token(event['session_id']) + evidence.token(event['cwd']))
    path = BASE / (scope + '-' + evidence.token(event['turn_id']) + '.json')
    child = name in ('SubagentStart', 'SubagentStop') and event.get('agent_type') == 'readiness-reviewer'
    if not path.exists() and name != 'UserPromptSubmit' and not (child and BASE.exists()):
        return []
    BASE.mkdir(mode=0o700, exist_ok=True)
    if BASE.is_symlink() or BASE.stat().st_mode & 0o077:
        raise ValueError
    # Serialize routing only within this session and directory. Bounded wait.
    lock_path = BASE / (scope + '.lock')
    with os.fdopen(os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'r+') as lock:
        deadline = time.monotonic() + 0.6
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError
                time.sleep(0.01)
        os.utime(lock.fileno())
        target = route(event, scope, path)
        if name == 'SubagentStart' and target != path and os.fstat(lock.fileno()).st_size:
            return []
        return process(event, target, lock) if target else []


def main():
    os.umask(0o077)
    event = None
    try:
        raw = sys.stdin.buffer.read(MAX_EVENT + 1)
        if len(raw) > MAX_EVENT:
            raise ValueError
        event = json.loads(raw)
        if not isinstance(event, dict):
            raise ValueError
        messages = observe(event)
    except Exception:
        # Never echo tool arguments, exceptions or paths into a chat.
        messages = ['Harness: событие не удалось проверить.']
    result = {}
    if messages:
        message = ' '.join(dict.fromkeys(messages))
        result['systemMessage'] = message
        if isinstance(event, dict):
            name = event.get('hook_event_name')
            if name in ('PreToolUse', 'PostToolUse', 'SubagentStart'):
                result['hookSpecificOutput'] = {'hookEventName': name, 'additionalContext': message}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
