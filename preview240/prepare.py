"""Build an isolated preview from a pinned data snapshot and this update."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group(required=True)
mode.add_argument('--base', type=Path, help='MagBench data v0.2.3 directory')
mode.add_argument('--offline-test', action='store_true', help='Only prepare offline checks')
args = parser.parse_args()
if args.base:
    for name, expected in json.loads((root / 'base.sha256.json').read_text()).items():
        source = args.base / name
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Unexpected base data for {name}')
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, root / name)
shutil.copytree(root / 'delta', root, dirs_exist_ok=True)
dest = root / 'benchmark_runner'
shutil.copytree(root.parent / 'benchmark_runner', dest, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('__pycache__', '*.egg-info', 'build', '*.pyc'))
for module in (root / 'runner').glob('*.py'):
    shutil.copy2(module, dest / 'magbench' / module.name)
shutil.copy2(root / 'RUNNER.md', dest / 'README.md')
