"""Rebuild a NEW Codex profile from a trusted checkout. Python 3.11+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / "integrations/mac"
BASE = {"personal-agent-tools": (ROOT, ["personal-agent-kit", "consigliere"]),
        "morning-digest-local": (MAC / "morning-digest", ["morning-digest"])}


def load(path):
    return json.loads((MAC / path).read_text())


def checkout(name, spec, home, mirrors):
    rev = spec["commit"]
    path = home / "toolkit-sources" / name
    mirror = mirrors / name if mirrors else None
    if mirror and mirror.is_dir():
        # A local repository is only a transport. Never install its working tree.
        url = str(mirror.resolve())
    else:
        repo = spec.get("repo") or os.environ[spec["repo_env"]]
        url = "https://github.com/" + repo + ".git"
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    git = ["git", "-C", str(path)]
    subprocess.run(git + ["fetch", "-q", "--depth=1", url, rev], check=True)
    subprocess.run(git + ["checkout", "-q", "--detach", "FETCH_HEAD"], check=True)
    if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != rev:
        raise ValueError("Unexpected revision " + name)
    # Adapt only our disposable checkout. The upstream Codex and Claude
    # manifests use different IDs for the same Chrome plugin.
    if name == "claude-plugins-official":
        manifest = path / ".claude-plugin/marketplace.json"
        data = json.loads(manifest.read_text())
        chrome, = [v for v in data["plugins"] if v["name"] == "chrome-devtools-mcp"]
        chrome["name"] = "chrome-devtools"
        manifest.write_text(json.dumps(data))
    if name == "ponytail":
        manifest = path / ".agents/plugins/marketplace.json"
        data = json.loads(manifest.read_text())
        data["plugins"][0]["source"] = {"source":"local", "path":"./"}
        manifest.write_text(json.dumps(data))
    return path


def agency_files(source, spec):
    for rel, (name, description, expected) in spec["roles"].items():
        src = (source / rel).resolve()
        if not src.is_relative_to(source.resolve()):
            raise ValueError(rel)
        body = src.read_text().split("\n---", 1)[1].strip()
        for candidate in (body, body.replace("Claude", "Codex")):
            if hashlib.sha256(candidate.encode()).hexdigest() == expected:
                break
        else:
            raise ValueError("Changed role " + rel)
        role = dict(name=name, description=description, developer_instructions=candidate)
        data = "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k,v in role.items())
        if tomllib.loads(data) != role:
            raise ValueError(rel)
        yield src.stem + ".toml", data


def write_roles(home, agency=None):
    target = home / "agents"
    target.mkdir()
    for folder in (ROOT / "integrations/codex/agents", MAC / "roles"):
        for p in sorted(folder.glob("*.toml")):
            with (target / p.name).open("x") as out:
                out.write(p.read_text())
    if agency:
        for name, data in agency_files(agency, load("agency/roles.json")):
            with (target / name).open("x") as out:
                out.write(data)


def restore(home, extended, mirrors):
    if home.exists() or home.is_symlink():
        raise FileExistsError("Choose a new, absent profile directory")
    cli = shutil.which("codex")
    if not cli:
        raise RuntimeError("Codex CLI required")
    if extended and not (mirrors and (mirrors / "claude-kit").is_dir()) and not os.getenv("TOOLKIT_PRIVATE_REPO"):
        raise ValueError("Set TOOLKIT_PRIVATE_REPO=owner/repository or supply --mirrors with claude-kit")
    home.mkdir(mode=0o700, parents=True)
    env = dict(os.environ, CODEX_HOME=str(home))
    markets = BASE.copy()
    agency = None
    if extended:
        agency = checkout("agency-agents", load("agency/roles.json"), home, mirrors)
        for key, spec in load("external.json").items():
            markets[key] = (checkout(key, spec, home, mirrors), spec["plugins"])
    write_roles(home, agency)
    shutil.copytree(MAC / "skills", home / "skills", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    shutil.copyfile(MAC / "policy.md", home / "AGENTS.md")
    for market, (path, packages) in markets.items():
        def plugin(*args):
            subprocess.run([cli, "plugin", *args], env=env, cwd=home, check=True)
        plugin("marketplace", "add", str(path))
        for package in packages:
            plugin("add", package + "@" + market)
    # Codex also scans the shared user skill directory outside CODEX_HOME.
    legacy = Path.home() / ".agents/skills/init-project/SKILL.md"
    if legacy.is_file():
        with (home / "config.toml").open("a") as out:
            out.write('\n[[skills.config]]\npath = ' + json.dumps(str(legacy)) + '\nenabled = false\n')
    verify(home, extended)


def verify(home, extended):
    cfg = tomllib.loads((home / "config.toml").read_text())
    packages = {key: names for key, (_,names) in BASE.items()}
    roles = {p.name for d in (MAC / "roles", ROOT / "integrations/codex/agents") for p in d.glob("*.toml")}
    if extended:
        packages.update({k:v["plugins"] for k,v in load("external.json").items()})
        roles.update(Path(p).stem + ".toml" for p in load("agency/roles.json")["roles"])
    for name in roles:
        role = tomllib.loads((home / "agents" / name).read_text())
        if not role["developer_instructions"].strip():
            raise ValueError(name)
    for market,names in packages.items():
        for name in names:
            key = name + "@" + market
            if not cfg["plugins"][key]["enabled"] or not any((home/"plugins/cache"/market/name).glob("*")):
                raise ValueError(key)
    for path in (MAC / "skills").rglob("*"):
        if path.is_file() and (home / path.relative_to(MAC)).read_bytes() != path.read_bytes():
            raise ValueError(path.name)
    for market,(src,names) in BASE.items():
        for name in names:
            pkg = src / "plugins" / name if src == ROOT else src
            version = json.loads((pkg / "plugin.json").read_text())["version"]
            cache = home / "plugins/cache" / market / name / version
            for file in (pkg / "skills").glob("*/SKILL.md"):
                if (cache / file.relative_to(pkg)).read_bytes() != file.read_bytes():
                    raise ValueError(str(file))
    from check_duplicates import catalog, duplicates
    os.environ["CODEX_HOME"] = str(home.resolve())
    data = catalog(ROOT)
    conflicts = duplicates(data, ROOT)
    expected = {p.parent.name for p in (MAC / "skills").glob("*/SKILL.md")}
    for src, names in BASE.values():
        for name in names:
            folder = src / "plugins" / name if src == ROOT else src
            expected.update(name + ":" + f.parent.name for f in (folder / "skills").glob("*/SKILL.md"))
    active = {s["name"] for s in data[0]["skills"] if s["enabled"]}
    if expected - active or conflicts:
        raise ValueError(f"Missing: {sorted(expected - active)}. Duplicates: {sorted(conflicts)}")
    print("Verified", len(expected), "toolkit skills, no duplicate enabled names")
    print("Verified",len(roles),"roles and",sum(map(len,packages.values())),"plugins in",home)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home",type=Path)
    parser.add_argument("--full",action="store_true",help="Include external plugins and Agency Agents")
    parser.add_argument("--mirrors",type=Path,help="Local Git mirrors by marketplace name")
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    home = args.home.expanduser().absolute()
    if args.verify:
        verify(home,args.full)
    else:
        restore(home,args.full,args.mirrors)
