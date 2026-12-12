"""Compare fixed opponent policies on previously unseen public game families."""
import hashlib
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.belief_value.data import save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.policy import capture_choice, pursue
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_prior.inference import Prior

INVENTORY = ROOT / 'results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json'
MANIFEST = ROOT / 'data/public-top20-2026-11-13-v3/manifest.json'
MODEL = ROOT / 'results/sketch5-public-prior-foundation-2026-11-12-v2/current-95110001.json'
OUTPUT = ROOT / 'results/opponent-portfolio-frozen-model-fidelity-2026-11-14.json'
SALT = 'fogitos-frozen-opponent-generalization-v1'


def read_game(entry):
    path = ROOT / entry['path']
    assert sha(path) == entry['sha256']
    game = json.loads(path.read_text())
    assert game['id'] == entry['id']
    return game


def opening(game):
    return tuple(frame['move'] for frame in game['frames'][1:25])


def matchup(game):
    return tuple(sorted((game[s+'PlayerId'], game[s+'Version']) for s in ('white','black')))


def timestamp(game):
    return datetime.fromisoformat(game['createdAt']).timestamp()


def fresh_families():
    old = json.loads(INVENTORY.read_text())['games']
    old_ids = {g['id'] for g in old}
    last_old = max(timestamp(g) for g in old)
    seen_openings = {opening(read_game(entry)) for entry in old}
    manifest = json.loads(MANIFEST.read_text())
    assert manifest['bothTop20'] and manifest['activeVersionsOnly']
    entries = sorted(manifest['games'], key=lambda x: hashlib.sha256((SALT+x['id']).encode()).hexdigest())
    seen_matchups = set()
    for entry in entries:
        if entry['id'] in old_ids:
            continue
        g = read_game(entry)
        if timestamp(g) <= last_old+1800 or opening(g) in seen_openings or matchup(g) in seen_matchups:
            continue
        seen_openings.add(opening(g))
        seen_matchups.add(matchup(g))
        yield g, entry


def run():
    model = Prior(MODEL)
    rows = []
    for game, entry in fresh_families():
        count = Counter()
        for seat in ('white','black'):
            for row in export_actor(game, seat, stop_ply=79):
                f = row['features']
                if f['ply'] < 36:
                    continue
                actual = row['target']
                p = model(f)
                ranked = sorted(p, key=lambda m: (-p[m], m))
                cap = capture_choice(f['view'], f['legal'])
                push = pursue(f['view'], seat=='white', f['legal'])
                count['turns'] += 1
                count['learned'] += (ranked[0] == actual)
                count['learnedTop3'] += (actual in ranked[:3])
                count['capture'] += (cap == actual)
                count['pressure'] += (push == actual)
                count['eitherRule'] += (actual in (cap,push))
                count['uniformNLL'] += math.log(len(p))
                count['modelNLL'] -= math.log(p[actual])
        rows.append(dict(game=entry['id'], sha256=entry['sha256'], matchup=matchup(game), counts=dict(count)))
        if len(rows)==64:
            break
    total = Counter()
    for row in rows:
        total.update(row['counts'])
    assert len(rows)>=1 and total['turns']>0
    out = dict(model=str(MODEL.relative_to(ROOT)), modelSha256=sha(MODEL), manifestSha256=sha(MANIFEST),
               originalInventorySha256=sha(INVENTORY), salt=SALT, games=rows, totals=dict(total),
               eligibleGames=sum(bool(r['counts']) for r in rows),
               design='At most 64 salted game IDs after the original entire corpus plus 30 minutes. One per unordered team/version pair and unique first 24 plies versus all original games and earlier sampled games. Both seats, plies 36–79. Fixed chronological sample and frozen model, prediction only.')
    if OUTPUT.exists():
        assert json.loads(OUTPUT.read_text())==json.loads(json.dumps(out))
    else:
        save(OUTPUT,out)
    print(len(rows),out['eligibleGames'],dict(total))


if __name__ == '__main__':
    with compute_slot('private opponent prediction on later arena game families'):
        run()
