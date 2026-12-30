#!/usr/bin/env python3
"""Offline publication checks; Python 3.9+, no third-party dependencies."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {'consigliere': ('consigliere', '3.10.0', 6),
            'personal-agent-kit': ('personal-agent-kit', '0.8.0', 35)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def package_files(package):
    return sorted(p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file())


# Scan paths and content. Use synthetic fragments in tests so fixtures can ship.
PRIVATE_MARKERS = re.compile(
    r'github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|'
    r'AKIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{12,}|'
    r'(?i:https?://[^/?#\s]*?\.(?:internal|corp|local)\.?(?![\w.-])|'
    r'https?://[^/\s:@]+:[^/\s@]+@|[a-z]:\\Users\\[^\\\s]+|'
    r'bearer\s+[a-z0-9._~-]{20,}|sk-[a-z0-9_-]{20,})'
)


def check(root=ROOT):
    root = root.resolve()
    files = []
    for p in root.rglob('*'):
        rel = p.relative_to(root)
        if rel.parts[0] in {'.git', 'dist'} or (rel.parts[0] != 'plugins' and '__pycache__' in rel.parts):
            continue
        require(not p.is_symlink(), 'symlink: ' + str(rel))
        if not p.is_file():
            continue
        require(p.suffix in {'.md', '.json', '.yaml', '.yml', '.py', '.toml'} or p.name in {'LICENSE', '.gitignore'}, 'unexpected file: ' + str(rel))
        text = p.read_text(encoding='utf-8')
        require(not re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|/(?:Users|home)/[^\s]+|sk-[A-Za-z0-9]{20,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY|pluginrel_[a-z0-9]+|plugins_[a-z0-9]{20,}', text), 'possible private data: ' + str(rel))
        require(not PRIVATE_MARKERS.search(rel.as_posix() + '\n' + text), 'possible private data: ' + str(rel))
        if p.suffix == '.json':
            json.loads(text)
        if p.suffix == '.md':
            for target in re.findall(r'\]\(([^)]+)\)', text):
                if '://' in target or target.startswith('#'):
                    continue
                dest = (p.parent / target.split('#')[0]).resolve()
                require(dest.is_relative_to(root) and dest.exists(), 'broken local link: ' + str(rel) + ': ' + target)
        files.append(rel.as_posix())
    market = json.loads((root / '.agents/plugins/marketplace.json').read_text())
    require(market['name'] == 'personal-agent-tools', 'marketplace identity')
    entries = {p['name']: p for p in market['plugins']}
    require(set(entries) == {v[0] for v in PACKAGES.values()}, 'marketplace packages')
    seen_skills = set()
    for folder, (name, version, count) in PACKAGES.items():
        package = root / 'plugins' / folder
        manifest = json.loads((package / 'plugin.json').read_text())
        legacy = json.loads((package / '.codex-plugin/plugin.json').read_text())
        require(manifest.get('$schema') == 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json', 'schema: ' + name)
        require(manifest['name'] == name and manifest['version'] == version, 'identity/version: ' + name)
        for key in ('name', 'version', 'description', 'license', 'author'):
            require(manifest.get(key) == legacy.get(key), 'manifest mismatch: ' + name + ': ' + key)
        require(manifest['license'] == 'MIT', 'license: ' + name)
        require(manifest['extensions']['com.openai']['interface'] == legacy['interface'], 'interface mismatch: ' + name)
        require(legacy['skills'].rstrip('/') == './skills', 'skill discovery: ' + name)
        entry = entries[name]['source']
        require(entry['source'] == 'local' and (root / entry['path']).resolve() == package.resolve(), 'marketplace path: ' + name)
        skills = list((package / 'skills').glob('*/SKILL.md'))
        require(len(skills) == count, 'skill count: ' + name)
        for skill in skills:
            text = skill.read_text()
            match = re.match(r'---\nname: ([a-z0-9-]+)\ndescription: "([^\n]+)"\n---\n', text)
            require(match is not None and match[1] == skill.parent.name, 'frontmatter: ' + str(skill))
            require(match[1] not in seen_skills, 'duplicate skill: ' + match[1])
            seen_skills.add(match[1])
            for target in re.findall(r'\]\(([^)]+)\)', text):
                if '://' not in target and not target.startswith('#'):
                    resolved = (skill.parent / target.split('#')[0]).resolve()
                    require(resolved.is_relative_to(skill.parent), 'non-portable reference: ' + str(skill))
        for rel in package_files(package):
            require(rel in {'plugin.json', '.codex-plugin/plugin.json', 'README.md', 'CHANGELOG.md', 'LICENSE'} or rel.startswith('skills/'), 'unexpected package component: ' + rel)
        require('Permission is hereby granted' in (package / 'LICENSE').read_text(), 'MIT text: ' + name)
    roles = root / 'integrations/codex/agents'
    required = {'ui-prototype-designer', 'readiness-reviewer', 'technical-writer',
                'senior-architect-adr', 'senior-dev-planner',
                'evidence-auditor', 'regression-reviewer'}
    require({p.stem for p in roles.glob('*.toml')} == required, 'role inventory')
    for path in roles.glob('*.toml'):
        role_text = path.read_text()
        # This role intentionally uses only two JSON-compatible TOML strings and
        # one multiline literal-free string. Reject unsupported shape, don't guess.
        role = re.fullmatch(r'name = ("[^"\n]+")\ndescription = ("[^"\n]+")\ndeveloper_instructions = """\n([\s\S]+)\n"""\s*', role_text)
        require(role is not None and json.loads(role[1]) == path.stem and bool(json.loads(role[2]).strip()) and bool(role[3].strip()), 'invalid role: ' + path.name)
        require('"""' not in role[3] and '\\' not in role[3], 'unsupported role string escape')
    require('Copyright (c) 2026 Bergside' in (root / 'plugins/personal-agent-kit/skills/ui-prototype/references/LICENSE').read_text(), 'third-party attribution')
    return files


if __name__ == '__main__':
    print(f'OK: {len(check())} source files; 2 packages; {sum(info[2] for info in PACKAGES.values())} skills; private-data pattern scan.')
