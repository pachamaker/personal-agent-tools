"""Read-only comparison of local Codex files with a selected toolkit profile."""
import os
from pathlib import Path
import tomllib

from . import restore_mac as mac


def inspect(user, profile, projects=()):
    desktop = user / ".codex"
    findings = []
    selected = mac.selection(profile)
    if Path(os.environ.get("CODEX_HOME") or desktop).expanduser().resolve() != desktop.resolve():
        findings.append("profile: CODEX_HOME differs from ~/.codex")
    expected = {f"agents/{n}.toml": mac.ROLES[n] for n in selected["roles"]}
    expected.update({f"skills/{n}/SKILL.md": mac.SKILLS[n]/"SKILL.md"
                     for n in selected["skills"] if mac.SKILLS[n].parent == mac.MAC/"skills"})
    plugins = {n+"@"+m for m, names in mac.selected_markets(selected).items() for n in names}
    for rel, src in sorted(expected.items()):
        dest = desktop/rel
        if not dest.is_file():
            findings.append("missing: "+rel)
        elif dest.read_bytes() != src.read_bytes():
            findings.append("changed: "+rel)
    locations = [(desktop, "desktop"), (user/".agents", "shared")]
    for project in projects:
        if not project.is_dir():
            raise ValueError(f"Unknown project: {project}")
        locations.extend((project/k, project.name+"/"+k) for k in (".codex", ".agents"))
    for root, name in locations:
        for pattern in ("agents/*.toml", "skills/*/SKILL.md"):
            for path in sorted(root.glob(pattern)):
                rel = str(path.relative_to(root))
                if root == desktop and (rel in expected or rel.startswith("skills/.system/")):
                    continue
                findings.append(f"extra: {name}/{rel}")
        config = root/"config.toml"
        if root == desktop or config.is_file():
            cfg = tomllib.loads(config.read_text())
            active = {k for k,v in cfg.get("plugins", {}).items() if v.get("enabled")}
            for key in sorted(active-plugins):
                if key.rsplit("@",1)[-1] not in {"openai-bundled","openai-primary-runtime"}:
                    findings.append(f"extra: {name}/plugins/{key}")
            if root == desktop:
                for key in sorted(plugins-active):
                    findings.append("missing: "+key)
            for role, value in cfg.get("agents", {}).items():
                if isinstance(value, dict):
                    findings.append(f"inline: {name}/agents/{role}")
    return findings
