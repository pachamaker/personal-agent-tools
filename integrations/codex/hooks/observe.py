"""Local Codex command hook. An observation can never approve or reject a call."""
import json
import os
from pathlib import Path
import sys

MAX_EVENT = 2 * 1024 * 1024


def observe(event):
    return []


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
