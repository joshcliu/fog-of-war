"""Audit frozen search decisions and the two pinned pre-search book entries.

This is an evidence contract, not a bot patch. The old search/guard contract is
unchanged. Book verification uses only the player's private observation.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import tarfile

from benchmarks.misty_soft_selection.guard_contract import audit_row

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'benchmarks/misty_bridge/upstream-5ba2c31.tar.gz'
ARCHIVE_SHA = '648761e3d8b7ca0186c1ce42545b53d16d6ec738b44ca40d8f2e09651dd4c0f7'


@lru_cache(maxsize=1)
def forced_entries():
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA
    with tarfile.open(ARCHIVE) as archive:
        entries = json.load(archive.extractfile('src/fow_chess/data/opening_book.json'))['entries']
    entries = [e for e in entries if e['action'] == 'force']
    assert len(entries) == 2 and not any(e.get('history_fingerprint') for e in entries)
    assert {e['move'] for e in entries} == {'g1f3', 'd5e4'}
    return entries


def audit_decision(row, observation, side):
    if row['source'] != 'book':
        assert row.get('policyAction') != 'opening_book:pre'
        return audit_row(row)
    assert side in ('white', 'black')
    assert len(observation) == 64 and set(observation) <= set('?-PNBRQKpnbrqk')
    pieces = ','.join(f'{sq}:{p}' for sq, p in enumerate(observation) if p not in '?-')
    mask = sum(1 << sq for sq, p in enumerate(observation) if p != '?')
    fingerprint = f'{side[0]}|{pieces}|{mask}'
    assert any(e['fingerprint'] == fingerprint and e['move'] == row['move'] for e in forced_entries()), 'Unverified book decision'
    # These are the only forced moves in this archive. Check their legality from
    # visible squares alone; neither involves castling, en passant, or check.
    if row['move'] == 'g1f3':
        assert side == 'white' and observation[6] == 'N'
        assert observation[21] in '-pnbrqk'
    else:
        assert side == 'black' and observation[35] == 'p'
        assert observation[28] in 'PNBRQK'
    assert row['policyAction'] == 'opening_book:pre'
    assert row['iterations'] == row['treeNodes'] == row['inputWorlds'] == 0
    assert row['currentWorlds'] > 0 and row['kingGuard'] is None
    assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply']
    assert row['snapshot']['digest'] == row['digest']
    for key in ('roots', 'commits', 'guards', 'error', 'searchInterrupted',
                'guardIncomplete', 'completedPolicyRetained', 'retainedCommitStage', 'retainedCommitUsed'):
        assert not row[key], key
    return 0
