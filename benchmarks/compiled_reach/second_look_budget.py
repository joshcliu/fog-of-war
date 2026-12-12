"""Account for unused decision time without changing gameplay."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main():
    base = ROOT / 'results/sketch5-compiled-reach-games-2026-11-14-rc1'
    protocol = ROOT / 'benchmarks/plans/compiled-second-look-budget-rc1.json'
    audit = {r['game']:r for r in read(ROOT / 'results/compiled-reach-match-review-rc1.json')['records']}
    counts = defaultdict(Counter)
    games = []
    for match in read(base / 'protocol.json')['games']:
        if match['stage'] != 'population':
            continue
        trace = base / match['id'] / 'game/candidate.jsonl'
        assert sha(trace) == audit[match['id']]['trace']
        stats = Counter()
        for r in map(json.loads, trace.read_text().splitlines()):
            if r['ply'] < 16:
                continue
            stats['turns'] += 1
            stats['emergency'] += int(r['source']=='emergency')
            guard = r.get('kingGuard') or {}
            actions = set(guard.get('values', {}))
            if not (r['source']=='search' and r['enumerationComplete'] and r['currentWorlds']>32
                    and not r['error'] and not r['uci']['restarts'] and not r['uci']['hardKills']
                    and len(actions)>=2 and guard.get('completed') and r['move'] in actions
                    and guard['input'] in actions and guard['output'] in actions):
                continue
            stats['eligible'] += 1
            if r['budgetSeconds'] - r['decisionSeconds'] >= r['decisionSeconds'] + .25:
                stats['couldFitAtFirstDecisionCost'] += 1
        stats['games'] = 1
        stats['gamesWithOpportunity'] = int(stats['couldFitAtFirstDecisionCost'] > 0)
        counts[match['opponent']].update(stats)
        games.append(dict(id=match['id'], counts=stats))
    passed = all(x['gamesWithOpportunity']>=8 and x['couldFitAtFirstDecisionCost']>=.1*x['eligible'] and x['eligible']
                 for x in counts.values())
    save(ROOT / read(protocol)['output'], dict(protocol=sha(protocol), opponents=counts, games=games,
         passed=passed, measuredSecondDecisions=0))
    print(json.dumps(dict(passed=passed, opponents=counts)))


if __name__ == '__main__':
    with compute_slot('second look opportunity audit'):
        main()
