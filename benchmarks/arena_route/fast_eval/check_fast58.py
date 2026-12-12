#!/usr/bin/env python3
"""Dry run: do the fast58 edits of prepare.py apply to an existing worker's sources? (reads only)

  python check_fast58.py WORKER_DIR [FAST58|FAST59]     (FAST59 is checked against a fast58 worker)
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location('prepare', Path(__file__).with_name('prepare.py'))
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
bad = 0
stage = sys.argv[2] if len(sys.argv) > 2 else 'FAST58'
for name, edits in (('native/belief.cpp', getattr(prepare, stage + '_BELIEF')), ('native/brain.cpp', getattr(prepare, stage + '_BRAIN'))):
    text = (Path(sys.argv[1]) / name).read_text()
    for old, new in edits:
        if text.count(old) != 1:
            bad += 1
            print(f'{name}: {text.count(old)} matches for {old[:70]!r}')
        text = text.replace(old, new)
print('all edits apply' if not bad else f'{bad} edits do not apply')
