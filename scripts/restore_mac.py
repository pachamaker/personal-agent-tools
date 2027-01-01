"""Rebuild a NEW Codex profile from a trusted checkout. Python 3.11+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib
import re
from collections import Counter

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
        repo = spec["repo"]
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


DEVX = ROOT / "integrations/claude-code"
CORE = ROOT / "integrations/codex/core"
KIT = ROOT / "plugins/personal-agent-kit"
ROLES = {p.stem: p for d in (ROOT / "integrations/codex/agents", MAC / "roles")
         for p in d.glob("*.toml")}
SKILLS = {p.parent.name: p.parent for d in (KIT / "skills", MAC / "skills")
          for p in d.glob("*/SKILL.md")}
DEV_PLUGINS = sorted(p.name for p in (DEVX / "plugins").iterdir() if p.is_dir())
PROFILES = {p.stem: json.loads(p.read_text())["packs"] for p in (ROOT/"profiles").glob("*.yaml")}
PACKS = {p.parent.name: json.loads(p.read_text()) for p in (ROOT/"packs").glob("*/pack.yaml")}


def check_registry():
    plugins = DEV_PLUGINS + ["consigliere", "morning-digest"]
    for entry in load("external.json").values():
        plugins.extend(entry["plugins"])
    if len(SKILLS) != sum(1 for d in (KIT/"skills",MAC/"skills") for _ in d.glob("*/SKILL.md")):
        raise ValueError("Duplicate skill directory")
    if len(ROLES) != sum(1 for d in (ROOT/"integrations/codex/agents",MAC/"roles") for _ in d.glob("*.toml")):
        raise ValueError("Duplicate role directory")
    for key, sources in (("skills", SKILLS.keys()), ("roles", ROLES.keys()), ("plugins", plugins)):
        actual = Counter(x for pack in PACKS.values() for x in pack[key])
        if actual != Counter(sources):
            raise ValueError(f"{key}: extra {actual-Counter(sources)}, missing {Counter(sources)-actual}")
    cloud = [name for pack in PACKS.values() for name in pack.get("cloud", [])]
    if Counter(cloud) != Counter(load("cloud.json").keys()):
        raise ValueError("Cloud registry mismatch")
    if set(PROFILES["full"]) != set(PACKS):
        raise ValueError("Incomplete full profile")
    for profile, packs in PROFILES.items():
        if not packs or packs[0] != "core" or set(packs)-PACKS.keys() or len(set(packs)) != len(packs):
            raise ValueError(profile)
    for name, pack in PACKS.items():
        if name != pack["name"] or not re.fullmatch("[a-z-]+",name):
            raise ValueError(name)


GROUPS = sorted({path.split("/")[0] for path in load("agency/roles.json")["roles"]})


def agency_spec(groups):
    spec = load("agency/roles.json")
    if groups:
        spec["roles"] = {p:v for p,v in spec["roles"].items() if p.split("/")[0] in groups}
    return spec


def selection(profile, extra=(), offline=False, groups=()):
    check_registry()
    packs = list(dict.fromkeys([*PROFILES[profile], *extra]))
    plan = {key: sorted(item for name in packs for item in PACKS[name][key])
            for key in ("skills","roles","plugins")}
    if offline and (groups or "community" in packs):
        raise ValueError("Agency Agents requires external dependencies")
    if offline:
        plan["plugins"] = [p for p in plan["plugins"] if p in ("morning-digest","consigliere",*DEV_PLUGINS)]
    all_roles = any(PACKS[p].get("agency") for p in packs)
    plan.update(profile=profile, packs=packs, offline=offline,
                groups=[] if all_roles else list(groups), agency=all_roles or bool(groups))
    return plan


def write_roles(home, agency=None, names=None, groups=()):
    target = home / "agents"
    target.mkdir()
    for name in sorted(ROLES if names is None else names):
        with (target / (name+".toml")).open("x") as out:
            out.write(ROLES[name].read_text())
    if agency:
        for name, data in agency_files(agency, agency_spec(groups)):
            with (target / name).open("x") as out:
                out.write(data)


def selected_markets(plan):
    chosen = set(plan["plugins"])
    markets = {"personal-agent-tools":["personal-agent-kit"]}
    if "consigliere" in chosen:
        markets["personal-agent-tools"].append("consigliere")
    if "morning-digest" in chosen:
        markets["morning-digest-local"] = ["morning-digest"]
    for k, entries in [("toolkit-devx",DEV_PLUGINS), *[(k,v["plugins"]) for k,v in load("external.json").items()]]:
        if chosen.intersection(entries):
            markets[k] = sorted(chosen.intersection(entries))
    return markets


def stage_plugins(home, plan, markets):
    # Keep marketplace references independent of the original checkout and
    # preserve the Kit namespace even when only some skills are selected.
    path = home / "toolkit-sources/personal-agent-tools"
    manifest = Path(".agents/plugins/marketplace.json")
    data = json.loads((ROOT / manifest).read_text())
    data["plugins"] = [p for p in data["plugins"] if p["name"] in markets["personal-agent-tools"]]
    (path / manifest).parent.mkdir(parents=True)
    (path / manifest).write_text(json.dumps(data))
    ignore = shutil.ignore_patterns(".DS_Store", "__pycache__", ".venv", "*.pyc")
    for name in markets["personal-agent-tools"]:
        src = ROOT/"plugins"/name
        def omit(folder, entries):
            excluded = set(ignore(folder, entries))
            if Path(folder) == KIT / "skills":
                excluded.update(set(entries) - set(plan["skills"]))
            return excluded
        dest = path/"plugins"/name
        shutil.copytree(src,dest,ignore=omit)
        if src == KIT:
            count = len(list((dest/"skills").glob("*/SKILL.md")))
            total = len(list((KIT/"skills").glob("*/SKILL.md")))
            if count != total:
                for rel in ("plugin.json",".codex-plugin/plugin.json"):
                    manifest_file = dest/rel
                    text = manifest_file.read_text().replace(f"{total} portable workflows",f"{count} selected workflows")
                    text = text.replace(f"{total} навыков",f"Выбрано навыков — {count}")
                    manifest_file.write_text(text)
    for name, src in (("morning-digest-local", MAC/"morning-digest"),("toolkit-devx", DEVX)):
        if name in markets:
            shutil.copytree(src, path.parent / name, ignore=ignore)


def restore(home, extended=False, mirrors=None, *, plan=None):
    if home.exists() or home.is_symlink():
        raise FileExistsError("Choose a new, absent profile directory")
    cli = shutil.which("codex")
    if not cli:
        raise RuntimeError("Codex CLI required")
    home = home.resolve()
    plan = plan or selection("full" if extended else "founder",offline=not extended)
    home.mkdir(mode=0o700,parents=True)
    markets = selected_markets(plan)
    stage_plugins(home, plan, markets)
    env = dict(os.environ, CODEX_HOME=str(home))
    agency = checkout("agency-agents",load("agency/roles.json"),home,mirrors) if plan["agency"] else None
    write_roles(home, agency, plan["roles"], plan["groups"])
    for name in plan["skills"]:
        if SKILLS[name].parent == MAC/"skills":
            shutil.copytree(SKILLS[name], home/"skills"/name)
    rules = (MAC/"policy.md").read_text() + "\n" + (CORE/"AGENTS.md").read_text()
    (home/"AGENTS.md").write_text(rules)
    for p in CORE.glob("*.md"):
        if p.name not in ("AGENTS.md","README.md"):
            shutil.copyfile(p,home/p.name)
    external = load("external.json")
    for key, names in markets.items():
        path = home/"toolkit-sources"/key
        if key in external:
            checkout(key,external[key],home,mirrors)
        subprocess.run([cli,"plugin","marketplace","add",str(path)],env=env,cwd=home,check=True)
        for name in names:
            subprocess.run([cli,"plugin","add",name+"@"+key],env=env,cwd=home,check=True)
    legacy = Path.home()/".agents/skills/init-project/SKILL.md"
    if legacy.is_file():
        with (home/"config.toml").open("a") as out:
            out.write('\n[[skills.config]]\npath = '+json.dumps(str(legacy))+'\nenabled = false\n')
    (home/"toolkit.json").write_text(json.dumps(plan,indent=2)+"\n")
    verify(home)


def verify(home, extended=None):
    home = home.resolve()
    plan = json.loads((home/"toolkit.json").read_text())
    if plan != selection(plan["profile"],plan["packs"],plan["offline"],plan.get("groups",[])):
        raise ValueError("Profile manifest differs from the toolkit")
    if extended is True and not plan["agency"]:
        raise ValueError("Expected full installation")
    cfg = tomllib.loads((home/"config.toml").read_text())
    markets = selected_markets(plan)
    expected = set()
    for name in plan["skills"]:
        source = SKILLS[name]
        if source.parent == MAC/"skills":
            dest = home/"skills"/name
            expected.add(name)
        else:
            dest = home/"toolkit-sources/personal-agent-tools/plugins/personal-agent-kit/skills"/name
            expected.add("personal-agent-kit:"+name)
        if (dest/"SKILL.md").read_bytes() != (source/"SKILL.md").read_bytes():
            raise ValueError(name)
    roles = {name+".toml":ROLES[name].read_text() for name in plan["roles"]}
    if plan["agency"]:
        roles.update(agency_files(home/"toolkit-sources/agency-agents",agency_spec(plan.get("groups",[]))))
    for name,source in roles.items():
        content = (home/"agents"/name).read_text()
        if content != source or not tomllib.loads(content)["developer_instructions"].strip():
            raise ValueError(name)
    for market,names in markets.items():
        for name in names:
            key = name+"@"+market
            cache = home/"plugins/cache"/market/name
            if not cfg["plugins"][key]["enabled"] or not any(cache.glob("*")):
                raise ValueError(key)
            if market in BASE:
                src = ROOT/"plugins"/name if market=="personal-agent-tools" else MAC/"morning-digest"
                version = json.loads((src/"plugin.json").read_text())["version"]
                for f in (src/"skills").glob("*/SKILL.md"):
                    if name=="personal-agent-kit" and f.parent.name not in plan["skills"]:
                        continue
                    expected.add(name+":"+f.parent.name)
                    if (cache/version/f.relative_to(src)).read_bytes()!=f.read_bytes():
                        raise ValueError(f.name)
    if __package__:
        from .check_duplicates import catalog, duplicates
    else:
        from check_duplicates import catalog, duplicates
    previous = os.environ.get("CODEX_HOME")
    try:
        os.environ["CODEX_HOME"] = str(home)
        data = catalog(ROOT)
    finally:
        if previous is None:
            del os.environ["CODEX_HOME"]
        else:
            os.environ["CODEX_HOME"] = previous
    conflicts = duplicates(data, ROOT)
    active = {s["name"] for s in data[0]["skills"] if s["enabled"]}
    unexpected = {n for n in active-expected if n.startswith(("personal-agent-kit:", "consigliere:", "morning-digest:"))}
    if expected-active or unexpected or conflicts or "init-project" in active:
        raise ValueError(f"Missing: {sorted(expected-active)}, extra: {unexpected}, duplicates: {sorted(conflicts)} or legacy init-project")
    print("Verified",len(expected),"toolkit skills, no duplicate enabled names")
    print("Verified",len(roles),"roles and",sum(map(len,markets.values())),"plugins in",home)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home",type=Path)
    parser.add_argument("--full",action="store_true")
    parser.add_argument("--mirrors",type=Path)
    parser.add_argument("--verify",action="store_true")
    args = parser.parse_args()
    home = args.home.expanduser().absolute()
    if args.verify:
        verify(home,args.full)
    else:
        restore(home,args.full,args.mirrors)
