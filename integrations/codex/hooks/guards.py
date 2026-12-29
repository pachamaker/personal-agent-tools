"""Advisory checks only. Policy is explicit and scoped to one Codex turn."""
from pathlib import Path
import re
import shlex

from evidence import command, git, token
from harness_privacy import PERSONAL, PRIVATE_MARKERS

SETTINGS = {'allow_file_changes', 'allow_publish', 'allow_merge', 'protected_paths', 'publication'}
WRITE = 'Изменение файлов выходит за границы задачи.'
PUBLISH = 'Публикация выходит за границы задачи.'
MERGE = 'Слияние выходит за границы задачи.'
PROTECTED = 'Действие затрагивает защищённый путь.'
UNVERIFIED = 'Состав публикации не удалось подтвердить. Проверьте адрес и диапазон коммитов вручную.'
PRIVATE = 'В публикации возможны личные данные, секреты или локальная конфигурация.'
ADDRESS = 'Проверьте адреса автора и коммитера. Ожидается GitHub noreply.'
DEST = 'Адрес публикации не совпадает с заданным репозиторием.'


def settings(options, cwd):
    policy = {}
    for key in ('allow_file_changes', 'allow_publish', 'allow_merge'):
        value = options.get(key, True)
        if type(value) is not bool:
            raise ValueError
        policy[key] = value
    paths = options.get('protected_paths', [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise ValueError
    policy['protected'] = [token(str((cwd / path).resolve())) for path in paths]
    if 'publication' in options:
        info = options['publication']
        if not re.fullmatch(r'[0-9a-f]{40}(?:[0-9a-f]{24})?', info['base']):
            raise ValueError
        if not re.fullmatch(r'[\w.-]+/[\w.-]+', info['repo']):
            raise ValueError
        policy['publication'] = [info['base'], token(info['repo'].lower())]
    return policy


def destinations(tool, line, words):
    if tool == 'apply_patch':
        return re.findall(r'^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$', line, re.M)
    if tool != 'Bash':
        return []
    targets = re.findall(r'(?<![<>])>>?\s*([^\s;&|]+)', line)
    if words and words[0] in ('rm', 'touch', 'mkdir', 'tee', 'mv', 'cp', 'rmdir', 'truncate'):
        args = [s for s in words[1:] if not s.startswith('-')]
        targets.extend(args[-1:] if words[0] == 'cp' else args)
    return [s.strip('\'"') for s in targets]


def protected(path, cwd, policy):
    path = (cwd / path).resolve()
    return any(token(str(p)) in policy['protected'] for p in (path, *path.parents))


def publication(cwd, words, policy):
    """Inspect explicit git push of HEAD to a named GitHub remote. No fetch."""
    if 'publication' not in policy or words[:2] != ['git', 'push']:
        return [UNVERIFIED]
    base, expected = policy['publication']
    args = [w for w in words[2:] if w not in ('-u', '--set-upstream')]
    if len(args) != 2 or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]*', args[0]):
        return [UNVERIFIED]
    url = git(cwd, 'remote', 'get-url', '--push', '--all', args[0]).decode().strip()
    match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?', url, re.I)
    if not match or token(match[1].lower()) != expected:
        return [DEST]
    ref = args[1].split(':', 1)[0]
    if ref != 'HEAD' and ref != git(cwd, 'branch', '--show-current').decode().strip():
        return [UNVERIFIED]
    head = git(cwd, 'rev-parse', '--verify', 'HEAD').decode().strip()
    git(cwd, 'merge-base', '--is-ancestor', base, head)
    revision = base + '..' + head
    history = git(cwd, 'log', '-51', '--format=%ae%x00%ce', revision).splitlines()
    if not 0 < len(history) <= 50:
        return [UNVERIFIED]
    warnings = []
    for pair in history:
        if not all(re.fullmatch(rb'(?:[^@\s]+@users\.noreply\.github\.com|noreply@github\.com)', a, re.I)
                   for a in pair.split(b'\0')):
            warnings.append(ADDRESS)
            break

    # Inspect intermediate commits too, including data removed before the final commit.
    log = git(cwd, 'log', '--no-ext-diff', '--no-textconv', '--no-color', '--no-renames',
              '--diff-merges=first-parent', '--format=%B', '--patch', '--unified=0', revision)
    if b'Binary files ' in log or b'GIT binary patch' in log:
        warnings.append(UNVERIFIED)
    for line in log.decode().splitlines():
        if line.startswith('-') and not line.startswith('---'):
            continue
        if (PRIVATE_MARKERS.search(line) or PERSONAL.search(line) or
                re.search(r'^(?:diff --git|\+\+\+) .*?/(?:\.env(?:\.[^/ ]*)?|\.codex/config\.toml|id_rsa)(?: |$)', line)):
            warnings.append(PRIVATE)
            break
    return warnings


def before(event, policy, cwd):
    tool = event.get('tool_name', '')
    line = command(event) if tool in ('Bash', 'apply_patch') else ''
    try:
        words = shlex.split(line) if tool == 'Bash' else []
    except ValueError:
        words = []
    messages = []
    paths = destinations(tool, line, words)
    if paths or tool == 'apply_patch':
        if not policy['allow_file_changes']:
            messages.append(WRITE)
        if any(protected(p, cwd, policy) for p in paths):
            messages.append(PROTECTED)
    operation = tool.split('__')[-1] if tool.startswith('mcp__') else ''
    merge = (operation in ('merge_pull_request', 'enable_auto_merge') or
             words[:3] == ['gh', 'pr', 'merge'] or words[:2] == ['git', 'merge'])
    publish = (operation in ('create_pull_request', 'create_release', 'create_commit',
                             'create_branch', 'update_ref', 'create_file', 'update_file') or
               words[:2] == ['git', 'push'] or
               words[:3] in (['gh', 'pr', 'create'], ['gh', 'release', 'create']))
    if merge and not policy['allow_merge']:
        messages.append(MERGE)
    if publish and not policy['allow_publish']:
        messages.append(PUBLISH)
    if publish and ('publication' in policy or words[:2] == ['git', 'push']):
        try:
            messages.extend(publication(cwd, words, policy))
        except Exception:
            messages.append(UNVERIFIED)
    return messages
