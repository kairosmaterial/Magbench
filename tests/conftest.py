from pathlib import Path
import shutil
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'benchmark_runner'))


@pytest.fixture
def checkout(tmp_path):
    for name in ('datasets', 'site/assets'):
        shutil.copytree(ROOT/name, tmp_path/name)
    for name in ('preview240', 'tests', 'PROTOCOL.md', 'CONTRIBUTING.md'):
        (tmp_path/name).symlink_to(ROOT/name, target_is_directory=(ROOT/name).is_dir())
    return tmp_path
