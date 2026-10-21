"""Summarize frozen breadth-screen diagnostics; withhold WDL until both arms finish."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.root_budget_study import CHAMPION_SHA, metric_summary, metrics
from benchmarks.simulate import bootstrap_pairs


def summarize(plan_path):
    plan = json.loads(plan_path.read_text())
    paths, games, completed, incomplete = {}, {}, [], []
    for job in plan['jobs']:
        path = ROOT / job['output'] / 'summary.json'
        if not path.exists():
            incomplete.append(job['name'])
            continue
        try:
            batch = json.loads(path.read_text())
        except json.JSONDecodeError:
            # The existing match harness rewrites its partial summary directly.
            # A concurrent read can catch that write; count the pair next time.
            incomplete.append(job['name'])
            continue
        if len(batch['games']) != job['games']:
            incomplete.append(job['name'])
            continue
        config = batch['config']
        target = int(job['variant'].removeprefix('roots'))
        for field, expected in [('cppSha256', CHAMPION_SHA), ('opponentCppSha256', CHAMPION_SHA),
                                ('seconds', 1), ('worlds', target), ('opponent_worlds', 256),
                                ('base_time', 180), ('increment', 2), ('capacity', 1000000),
                                ('retained_worlds', 4096)]:
            if config.get(field) != expected:
                raise ValueError(f'{job["name"]}: unexpected {field}: {config.get(field)!r}')
        if sorted(g['color'] for g in batch['games']) != ['black', 'white']:
            raise ValueError('Incomplete paired-color batch')
        completed.append(job['name'])
        paths.setdefault(job['variant'], []).append(path)
        games.setdefault(job['variant'], []).extend(batch['games'])
    complete = not incomplete
    result = {'complete': complete, 'completedJobs': completed, 'incompleteJobs': incomplete,
              'completedGames': sum(len(group) for group in games.values()),
              'expectedGames': plan['expectedGames'], 'variants': {},
              'strengthResultsWithheldUntilComplete': not complete}
    for name, records in games.items():
        target = int(name.removeprefix('roots'))
        row = {'games': len(records), 'elapsedMatchSeconds': sum(g['seconds'] for g in records),
               'candidateFailures': sum(g['failure'] == g['color'] for g in records),
               'opponentFailures': sum(g['failure'] is not None and g['failure'] != g['color'] for g in records),
               'candidateMetrics': metric_summary(metrics(paths[name], 'candidate'), target),
               'opponentMetrics': metric_summary(metrics(paths[name], 'opponent'), 256)}
        if complete:
            scores = [g['score'] for g in records]
            row.update({'wins': scores.count(1), 'draws': scores.count(.5), 'losses': scores.count(0),
                        'points': sum(scores), 'scoreFraction': sum(scores) / len(scores),
                        'pairedBootstrap95': bootstrap_pairs(records),
                        'passesExploratoryScreen': sum(scores) >= plan['screenAdvanceRule']['minimumPointsOf24']
                                                  and row['candidateFailures'] == 0})
            row['byColor'] = {color: {'games': sum(g['color'] == color for g in records),
                                     'points': sum(g['score'] for g in records if g['color'] == color)}
                              for color in ('white', 'black')}
            row['pairedSeeds'] = {str(seed): [g['score'] for g in records if g['seed'] == seed]
                                  for seed in sorted({g['seed'] for g in records})}
        result['variants'][name] = row
    if complete:
        eligible = [(name, row) for name, row in result['variants'].items() if row['passesExploratoryScreen']]
        eligible.sort(key=lambda pair: (-pair[1]['scoreFraction'], pair[1]['candidateMetrics']['decisionSeconds']['median']))
        result['confirmationCandidate'] = eligible[0][0] if eligible else None
        result['interpretation'] = 'Exploratory selection only; no champion promotion without untouched confirmation and cross-opponent validation.'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = summarize(args.plan)
    text = json.dumps(result, indent=2) + '\n'
    if args.output:
        temporary = args.output.with_name(args.output.name + f'.{os.getpid()}.tmp')
        temporary.write_text(text)
        temporary.replace(args.output)
    print(text)


if __name__ == '__main__':
    main()
