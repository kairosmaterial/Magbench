"""Run the preview in a separate interpreter to isolate legacy leaderboard imports."""
from pathlib import Path
import subprocess
import sys


def test_preview240():
    preview = Path(__file__).resolve().parents[1] / "preview240"
    for args in (["prepare.py", "--offline-test"], ["tests/check.py"]):
        subprocess.run([sys.executable, *args], cwd=preview, check=True)
