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


def process(event, path):
    name = event['hook_event_name']
    cwd = Path(event['cwd']).resolve(strict=True)
    if name == 'UserPromptSubmit':
        path.unlink(missing_ok=True)
        for old in BASE.glob('*.json'):
            if not old.is_symlink() and time.time() - old.stat().st_mtime > 86400:
                old.unlink(missing_ok=True)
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
    is_ci = name == 'PostToolUse' and event.get('tool_name', '').endswith('__fetch_commit_workflow_runs')
    is_review = (name in ('SubagentStart', 'SubagentStop') and
                 event.get('agent_type') == 'readiness-reviewer')
    # Invalidate evidence before parsing potentially incomplete results.
    if is_test:
        state.pop('tested', None)
    if is_ci:
        state.pop('green', None)
    if is_review:
        state.pop('reviewed', None)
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
            path.unlink(missing_ok=True)
        elif is_test or is_ci or is_review:
            save(path, state)


def observe(event):
    name = event.get('hook_event_name')
    if not name or (name == 'UserPromptSubmit' and not event.get('prompt', '').startswith(PREFIX)):
        return []
    key = ''.join(evidence.token(event.get(k)) for k in ('session_id', 'turn_id', 'cwd'))
    # Hash the combined identifiers to keep the filename short. No transcripts.
    path = BASE / (evidence.token(key) + '.json')
    if name != 'UserPromptSubmit' and not path.exists():
        return []
    BASE.mkdir(mode=0o700, exist_ok=True)
    if BASE.is_symlink() or BASE.stat().st_mode & 0o077:
        raise ValueError
    with os.fdopen(os.open(BASE / 'lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return process(event, path)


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
