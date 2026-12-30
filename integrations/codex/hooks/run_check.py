"""Run a test explicitly in the caller's sandbox. Never invoked by an event handler."""
import hashlib
import json
import os
import subprocess
import sys


def identity(args):
    return hashlib.sha256(os.fsencode(os.getcwd()) + b'\0' + b'\0'.join(map(os.fsencode, args))).hexdigest()


def main():
    if len(sys.argv) < 3 or sys.argv[1] != '--':
        sys.exit('Expected -- PROGRAM [ARGS]')
    args = sys.argv[2:]
    tail = b''
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        for chunk in iter(lambda: proc.stdout.read(65536), b''):
            tail = (tail + chunk)[-768:]
        code = proc.wait()
    print(json.dumps(dict(harness_check=identity(args), exit_code=code,
                          tail=tail.decode(errors='replace'))))
    sys.exit(0 if code == 0 else 1)


if __name__ == '__main__':
    main()
