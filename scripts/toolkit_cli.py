"""Install immutable generations under a dedicated root, never overwrite ~/.codex."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid

from . import restore_mac as mac
from .check_duplicates import catalog, duplicates


def active(root, key="current"):
    link = root/key
    if not link.is_symlink():
        raise ValueError(f"No managed {key} profile under {root}")
    home = link.resolve(strict=True)
    if home.parent != (root/"generations").resolve() or not (home/"toolkit.json").is_file():
        raise ValueError(f"Unmanaged path: {link}")
    return home


def point(root, key, home):
    dest = root/key
    if dest.exists() and not dest.is_symlink():
        raise ValueError(f"Refusing to overwrite {dest}")
    tmp = root/("."+uuid.uuid4().hex)
    tmp.symlink_to(home.relative_to(root))
    tmp.replace(dest)


def run(args):
    mac.check_registry()
    root = args.root.expanduser().resolve()
    cmd = args.command
    if cmd == "audit":
        from .audit import inspect
        findings = inspect(Path.home(), args.profile, args.project)
        for finding in findings:
            print(finding)
        print("Codex configuration findings:",len(findings))
        if findings:
            raise SystemExit(1)
        return
    if cmd in ("install", "update", "rollback", "backup"):
        desktop = (Path.home()/".codex").resolve()
        if root.is_relative_to(desktop) or any(
                (root/k).resolve().is_relative_to(desktop)
                for k in ("current", "previous", "backup", "generations")):
            raise ValueError("Desktop profile protected")
    if cmd == "list":
        for key,p in sorted(mac.PACKS.items()):
            print(key, "—", p["title"])
            for field in ("skills","roles","plugins","project_only","optional","cloud"):
                if p.get(field):
                    print(" ", field, ", ".join(p[field]))
        for name, packs in mac.PROFILES.items():
            print(name, "=", ", ".join(packs))
        print("Agency:", ", ".join(mac.GROUPS))
        return
    if cmd in ("install","update"):
        old = active(root) if (root/"current").is_symlink() else None
        if cmd=="update" and not old:
            raise ValueError("Install a profile first")
        if old and cmd=="install" and not args.pack and not args.agency:
            raise ValueError("Use update or choose a separate --root")
        prev = json.loads((old/"toolkit.json").read_text()) if old else {}
        if old and args.profile:
            raise ValueError("Use a new --root to switch profiles")
        base = args.profile or prev.get("profile","minimal" if args.pack or args.agency else "founder")
        extras = [p for p in prev.get("packs",[]) if p not in mac.PROFILES[base]]
        groups = sorted(set(args.agency + prev.get("groups",[])))
        plan = mac.selection(base, extras+args.pack, args.local_only or prev.get("offline",False),groups)
        if args.dry_run:
            print(json.dumps(plan,indent=2))
            return
        if root == (Path.home()/".codex").resolve() or (root/"config.toml").exists():
            raise ValueError("Use an isolated toolkit root")
        if root.exists() and any(root.iterdir()) and not (root/".toolkit-root").is_file():
            raise ValueError("Unmanaged nonempty directory")
        root.mkdir(exist_ok=True,parents=True,mode=0o700)
        (root/".toolkit-root").touch()
        home = root/"generations"/uuid.uuid4().hex
        mac.restore(home,mirrors=args.mirrors,plan=plan)
        if old:
            point(root,"previous",old)
        point(root,"current",home)
    elif cmd=="rollback":
        old = active(root)
        home = active(root,"backup" if args.backup else "previous")
        point(root,"previous",old)
        point(root,"current",home)
    else:
        home = active(root)
        if cmd=="backup":
            point(root,"backup",home)
            print("Local profile checkpoint:",home)
        elif cmd=="doctor":
            mac.verify(home)
        elif cmd=="check-duplicates":
            os.environ["CODEX_HOME"] = str(home)
            cwd = Path.cwd().resolve()
            found = duplicates(catalog(cwd),cwd)
            if found:
                raise ValueError(found)
            print("No duplicate active skills in",cwd)
    print("CODEX_HOME =",root/"current")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.home()/".codex-toolkit")
    sub = parser.add_subparsers(dest="command",required=True)
    for name in ("list","doctor","check-duplicates","backup"):
        sub.add_parser(name)
    audit = sub.add_parser("audit", help="Compare local Codex with the toolkit")
    audit.add_argument("--project", type=Path, action="append", default=[])
    audit.add_argument("--profile", default="founder", choices=[k for k in mac.PROFILES if "community" not in mac.PROFILES[k]])
    sub.add_parser("rollback").add_argument("--backup",action="store_true")
    for name in ("install","update"):
        arg = sub.add_parser(name)
        arg.add_argument("--profile",choices=mac.PROFILES)
        arg.add_argument("--pack",choices=mac.PACKS,action="append",default=[])
        arg.add_argument("--agency",choices=mac.GROUPS,action="append",default=[])
        arg.add_argument("--local-only",action="store_true",help="Exclude external Git dependencies")
        arg.add_argument("--dry-run",action="store_true")
        arg.add_argument("--mirrors",type=Path)
    try:
        run(parser.parse_args())
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as err:
        parser.exit(1,f"{err}\n")
