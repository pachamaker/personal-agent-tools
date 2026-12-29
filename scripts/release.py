"""Validate the current run's packages and optionally publish a stable release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from check import PACKAGES, ROOT, require


def version(tag):
    part = r'(?:0|[1-9][0-9]*)'
    require(re.fullmatch(fr'v{part}\.{part}\.{part}', tag), 'expected vX.Y.Z')
    return tuple(map(int, tag[1:].split('.')))


def assets(directory):
    names = sorted(f'{name}-{v}.zip' for name, v, _ in PACKAGES.values())
    require(all(re.fullmatch(r'[a-z0-9-]+-[0-9]+\.[0-9]+\.[0-9]+\.zip', n)
                for n in names), 'unexpected package name')
    files = [directory / n for n in names + ['SHA256SUMS']]
    require(not directory.is_symlink() and set(directory.iterdir()) == set(files)
            and all(f.is_file() and not f.is_symlink() for f in files), 'unexpected release files')
    expected = sorted(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}' for p in files[:-1])
    require(sorted(files[-1].read_text().splitlines()) == expected, 'checksum mismatch')
    return files


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True).strip()


def release(repo, sha, tag, directory, publish=False):
    requested = version(tag)
    files = assets(directory)
    api = 'repos/' + repo
    previous = gh('api', api + '/releases/latest', '--jq', '.tag_name')
    require(requested > version(previous), 'version must be newer than Latest')
    refs = json.loads(gh('api', api + '/git/matching-refs/tags/' + tag))
    require(all(r['ref'] != 'refs/tags/' + tag for r in refs), 'tag already exists')
    require(gh('api', api + '/git/ref/heads/main', '--jq', '.object.sha') == sha,
            'main changed, start a new run')
    print(previous, '->', tag, sha, *(p.name for p in files), flush=True)
    if not publish:
        print('Preview only. No tag or release created.')
        return

    # Reserve the exact ref atomically. Never reuse or move an existing tag.
    gh('api', api + '/git/refs', '-X', 'POST', '-f', 'ref=refs/tags/' + tag, '-f', 'sha=' + sha)
    url = gh('release', 'create', tag, '--repo', repo, '--verify-tag', '--latest',
             '--title', 'Personal Agent Tools ' + tag, '--generate-notes', '--notes-start-tag', previous,
             '--notes', f'[Installation](https://github.com/{repo}/tree/{tag}#readme)',
             *(str(p) for p in files))
    print(url, flush=True)
    require(gh('api', api + '/git/ref/tags/' + tag, '--jq', '.object.sha') == sha, 'tag mismatch')
    require(gh('api', api + '/releases/latest', '--jq', '.tag_name') == tag, 'Latest mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        gh('release', 'download', tag, '--repo', repo, '--dir', tmp)
        for actual, expected in zip(assets(Path(tmp)), files):
            require(actual.read_bytes() == expected.read_bytes(), 'published file mismatch')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    require(os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and os.environ.get('GITHUB_REF') == 'refs/heads/main', 'dispatch from main only')
    sha = os.environ['GITHUB_SHA']
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() == sha,
            'checkout mismatch')
    release(os.environ['GITHUB_REPOSITORY'], sha, os.environ['RELEASE_TAG'], ROOT / 'dist', args.publish)


if __name__ == '__main__':
    main()
