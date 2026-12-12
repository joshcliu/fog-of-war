"""Measure how well two fixed private rollout policies imitate strong arena moves."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.policy import capture_choice, pursue
from benchmarks.public_policy.private_stream import export_actor

DATA = ROOT / 'data/public-top20-2026-11-13-v3/manifest.json'
OUTPUT = ROOT / 'results/opponent-portfolio-arena-fidelity-2026-11-14.json'
SALT = 'fogitos-portfolio-fidelity-v1'


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def evaluate(entry):
    raw = (ROOT / entry['path']).read_bytes()
    assert digest(raw) == entry['sha256']
    replay = json.loads(raw)
    assert replay['id'] == entry['id']
    counts = Counter()
    for side in ('white', 'black'):
        for row in export_actor(replay, side, stop_ply=79):
            f = row['features']
            if f['ply'] < 36:
                continue
            menu, view = f['legal'], f['view']
            actual = row['target']
            assert actual in menu
            capture = capture_choice(view, menu)
            pressure = pursue(view, side == 'white', menu)
            def visible_capture(move):
                return view[chess.parse_square(move[2:4])] not in '?-'
            counts['turns'] += 1
            counts['uniformExpectedHits'] += 1 / len(menu)
            counts['captureMatch'] += (capture == actual)
            counts['pressureMatch'] += (pressure == actual)
            counts['policiesDisagree'] += (capture != pressure)
            counts['eitherMatches'] += (actual in (capture, pressure))
            counts['hasVisibleCapture'] += any(visible_capture(m) for m in menu)
            counts['playedVisibleCapture'] += visible_capture(actual)
    return dict(id=entry['id'], sha256=entry['sha256'], counts=dict(counts))


def main():
    manifest_bytes = DATA.read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest['bothTop20'] and manifest['activeVersionsOnly']
    entries = sorted(manifest['games'], key=lambda e: digest((SALT + e['id']).encode()))[:64]
    assert len({e['id'] for e in entries}) == 64
    rows = [evaluate(entry) for entry in entries]
    counts = Counter()
    for row in rows:
        counts.update(row['counts'])
    out = dict(design='First 64 IDs sorted by salted SHA-256, both private perspectives, all plies 36 through 79 inclusive. No fitting or replay downloads. Descriptive sample only.',
               sourceManifest=digest(manifest_bytes), salt=SALT, eligibleGames=sum(bool(r['counts']) for r in rows),
               counts=dict(counts), games=rows)
    if OUTPUT.exists():
        assert json.loads(OUTPUT.read_text()) == out
    else:
        OUTPUT.write_text(json.dumps(out, indent=2) + '\n')
    print(out['eligibleGames'], dict(counts))


if __name__ == '__main__':
    with compute_slot('arena fidelity of private rollout policies'):
        main()
