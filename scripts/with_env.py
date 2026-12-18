"""Load an ignored Vercel env file without printing secrets, then run a command."""
import json
import os
import subprocess
import sys
from pathlib import Path


def load(path='.env.local'):
    for line in Path(path).read_text().splitlines():
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if value.startswith('"'):
            value = json.loads(value)
        os.environ[key] = value


if __name__ == '__main__':
    load()
    raise SystemExit(subprocess.call(sys.argv[1:]))
