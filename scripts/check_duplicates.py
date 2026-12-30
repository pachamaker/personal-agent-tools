"""Check the enabled skills reported by Codex for one working directory."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys
from threading import Timer


def request(server, number, method, params):
    message = dict(id=number, method=method, params=params)
    server.stdin.write(json.dumps(message) + '\n')
    server.stdin.flush()
    for line in server.stdout:
        reply = json.loads(line)
        if not isinstance(reply, dict):
            raise ValueError
        if reply.get('id') == number:
            if 'error' in reply or not isinstance(reply.get('result'), dict):
                raise ValueError
            return reply['result']
    raise ValueError


def catalog(cwd, *, hooks=False):
    with subprocess.Popen(['codex', 'app-server'], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding='utf-8') as server:
        timer = Timer(30, server.kill)
        timer.start()
        try:
            hello = {'clientInfo': {'name': 'skill_check', 'version': '1'}}
            if hooks:
                hello['capabilities'] = {'experimentalApi': True}
            request(server, 1, 'initialize', hello)
            server.stdin.write('{"method":"initialized"}\n')
            if hooks:
                return request(server, 2, 'hooks/list', {'cwds': [str(cwd)]})['data']
            return request(server, 2, 'skills/list', {
                'cwds': [str(cwd)], 'forceReload': True
            })['data']
        finally:
            timer.cancel()
            server.terminate()
            try:
                server.wait(timeout=2)
            except subprocess.TimeoutExpired:
                server.kill()


def duplicates(data, cwd):
    if not isinstance(data, list) or len(data) != 1:
        raise ValueError
    row = data[0]
    if row['cwd'] != str(cwd) or row['errors'] != [] or not isinstance(row['skills'], list):
        raise ValueError
    groups = defaultdict(list)
    for skill in row['skills']:
        if not isinstance(skill['enabled'], bool):
            raise ValueError
        if skill['enabled']:
            name, scope = skill['name'], skill['scope']
            if not all(isinstance(s, str) and s.strip() for s in (name, scope)):
                raise ValueError
            groups[name].append(scope)
    return {name: sorted(scopes) for name, scopes in groups.items() if len(scopes) > 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cwd', type=Path, default=Path('.'))
    args = parser.parse_args()
    try:
        cwd = args.cwd.resolve(strict=True)
        if not cwd.is_dir():
            raise ValueError
        conflicts = duplicates(catalog(cwd), cwd)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        print('Incomplete scan. Check Codex CLI, working directory and skill loading.', file=sys.stderr)
        return 2
    for name, scopes in sorted(conflicts.items()):
        print(json.dumps({'name': name, 'scopes': scopes}))
    if conflicts:
        return 1
    print('No duplicate enabled skill names.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
