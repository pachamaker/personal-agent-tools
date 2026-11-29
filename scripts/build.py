#!/usr/bin/env python3
"""Build separate reproducible archives, never the entire repository as a plugin."""
import hashlib
import zipfile
from check import ROOT, PACKAGES, check, package_files


def build(root=ROOT):
    check(root)
    output = root / 'dist'
    output.mkdir(exist_ok=True)
    sums = []
    for folder, (name, version, _) in PACKAGES.items():
        package = root / 'plugins' / folder
        # Documentation is source-only. License and skill references remain in ZIP.
        files = [p for p in package_files(package) if p not in {'README.md', 'CHANGELOG.md'}]
        target = output / f'{name}-{version}.zip'
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
            for rel in files:
                info = zipfile.ZipInfo(rel, (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                z.writestr(info, (package / rel).read_bytes())
        with zipfile.ZipFile(target) as z:
            if z.testzip() is not None or z.namelist() != files:
                raise ValueError('archive verification failed')
        sums.append(hashlib.sha256(target.read_bytes()).hexdigest() + '  ' + target.name)
    (output / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
    return sums


if __name__ == '__main__':
    print('\n'.join(build()))
