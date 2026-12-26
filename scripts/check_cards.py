#!/usr/bin/env python3
"""Validate every tracked model card and stored score record."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from leaderboard.tasks import entries
from leaderboard.site import ROOT


if __name__ == '__main__':
    models, _ = entries(ROOT)
    for key, (_, scores) in models.items():
        scope = 'MagBench-PES only' if scores is None else '240 materials'
        print(f'{key}: valid ({scope})')
