"""Descriptive clock/belief accounting from closed games; no engine execution."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(rows):
    searched = [r for r in rows if r['source'] in ('search', 'search_checkpoint')]
    summaries = {}
    for name, subset in [('all', rows), ('searched', searched)]:
        summaries[name] = dict(
            decisions=len(subset),
            medianClock=statistics.median(r['inputClockSeconds'] for r in subset) if subset else None,
            medianTurnSeconds=statistics.median(r['decisionSeconds'] for r in subset) if subset else None,
            medianBudgetSeconds=statistics.median(r['budgetSeconds'] for r in subset) if subset else None,
            meanTurnSeconds=statistics.mean(r['decisionSeconds'] for r in subset) if subset else None,
            meanBeliefSeconds=statistics.mean(r['beliefSeconds'] for r in subset) if subset else None,
            meanBudgetUsed=statistics.mean(r['decisionSeconds']/r['budgetSeconds'] for r in subset) if subset else None,
            incompleteCommitScans=sum(bool(r['guardIncomplete']) for r in subset),
            completeBeliefs=sum(bool(r['enumerationComplete']) for r in subset),
            truncatedBeliefs=sum(bool(r['truncated']) for r in subset),
            emptyInitialSupport=sum((r.get('idleBeliefBudget') or {}).get('initialWorlds') == 0 for r in subset),
            idleRescues=sum(bool((r.get('idleBeliefBudget') or {}).get('recovered')) for r in subset),
            extraBeliefSeconds=sum((r.get('idleBeliefBudget') or {}).get('extraSeconds', 0) for r in subset),
            emergencies=sum(r['source'] == 'emergency' for r in subset))
    return summaries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cohort', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    progress = json.loads((args.cohort / 'progress.json').read_text())
    groups = defaultdict(list)
    hashes, games = {}, []
    for game in progress['games']:
        folder = args.cohort / f"{game['arm']}-screen-{game['seed']}-{game['color']}" / 'game'
        assert (folder / 'summary.json').exists()
        summary = json.loads((folder / 'summary.json').read_text())['games'][0]
        assert summary['score'] == game['score'] and summary['failure'] == game['failure']
        record = {k: game[k] for k in ('arm', 'seed', 'color', 'score', 'failure', 'plies')}
        for role, suffix in [('candidate', 'metrics'), ('parent', 'opponent-metrics')]:
            path = folder / f"{game['seed']}-{game['color']}-{suffix}.jsonl"
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            hashes[str(path)] = sha(path)
            groups[game['arm'], role].extend(rows)
            record[role] = describe(rows)
        games.append(record)
    result = dict(closedGames=len(games), cohortCheckedAt=progress['checkedAt'],
                  summaries={arm: {role: describe(groups[arm, role]) for role in ('candidate', 'parent')}
                             for arm in ('a', 'b', 'ab')},
                  games=games, hashes=hashes, partial=True, newGames=0,
                  interpretation='Descriptive and decision-weighted, not a matched-position causal comparison. Opponents, private histories, clocks and game lengths differ. Extra search may change the trajectory as well as the clock; these data do not establish which causes emergencies.',
                  defaultChanged=False)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('games', 'hashes')}))


if __name__ == '__main__':
    main()
