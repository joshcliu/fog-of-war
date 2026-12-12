"""Read-only audit and private-perspective postmortems of anytime RC2 games.

Only closed games are inspected. Referee truth is used after decisions for
material and terminal-threat diagnosis; this module never runs a bot.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
import json
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compiled_reach.quick_matches_v4 import audit, activation, summary
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.leaf_learning.closed_review import final_decision, material
from benchmarks.live_belief import study as live
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard


def distribution(values):
    if not values:
        return None
    return dict(count=len(values), median=median(values), mean=sum(values)/len(values),
                minimum=min(values), maximum=max(values))


def review(plan_path, allow_partial=False):
    plan = read(plan_path)
    root = ROOT / plan['output']
    assert read(root / 'protocol.json') == plan
    roster = read(root / 'roster.json')
    pins = {str(plan_path.relative_to(ROOT)): sha(plan_path),
            str(Path(__file__).relative_to(ROOT)): sha(Path(__file__))}
    for name, expected in {**plan['hashes'], **plan['remoteHashes']}.items():
        path = ROOT / name
        if path.is_file():
            assert sha(path) == expected, name
            pins[name] = expected
    games = []
    streams = defaultdict(list)
    endings = []
    timeline = []
    starts = []
    for spec in plan['games']:
        directory = root / spec['arm'] / spec['id']
        folder = directory / 'game'
        if not (folder / 'summary.json').exists():
            assert allow_partial, ('Missing game', spec['id'])
            continue
        # An exclusive summary alone does not mean its postgame audit finished.
        if not (directory / 'execution.json').exists():
            assert allow_partial, ('Unclosed game', spec['id'])
            continue
        execution = read(directory / 'execution.json')
        assert execution['returncode'] == 0, (spec['id'], execution)
        record = read(folder / 'summary.json')
        assert all(record[k] == v for k, v in spec.items())
        replay = read(folder / 'replay.json')
        groups = [[json.loads(line) for line in (folder / (side + '.jsonl')).read_text().splitlines()]
                  for side in ('candidate', 'opponent')]
        with patch.object(live, 'strict_audit', audit):
            checked = live.audited_result(replay, groups, record,
                [roster['bots']['candidate'], roster['bots'][spec['opponent']]],
                plan['clocks'][spec['stage']])
        assert read(folder / ('audit-revalidated.json' if spec['stage'] == 'safety'
                              else 'audit.json')).get('passed', False)
        opponent = 'fixed' if spec['opponent'] == 'fixed' else 'release'
        for side, label, rows, arm in zip(('candidate', 'opponent'), ('growth', opponent),
                                        groups, ('growth', opponent)):
            launch = read(folder / (side + '.launch.json'))
            assert launch['candidate'] == plan['labels'][label]
            assert launch['isolated'] and not launch['globalSitePackages']
            activation(rows, arm)
        for f in folder.iterdir():
            if f.is_file():
                pins[str(f.relative_to(ROOT))] = sha(f)
        pins[str((directory / 'execution.json').relative_to(ROOT))] = sha(directory / 'execution.json')
        starts.append(folder / 'startup-admission.jsonl')
        games.append(record)
        if spec['stage'] != 'population':
            continue
        for name, rows in zip(('growth', opponent), groups):
            streams[spec['opponent'] + '/' + name].extend(rows)
        frames = replay['frames']
        board = FowBoard()
        rows_by_ply = {r['ply']: r for r in groups[0]}
        material_rows = []
        for frame in frames:
            if frame['ply']:
                board.push_uci(frame['move'])
            if frame['ply'] in rows_by_ply:
                row = rows_by_ply[frame['ply']]
                material_rows.append(dict(ply=frame['ply'], move=row['move'],
                    lead=material(board, spec['color'] == 'white'), source=row['source'],
                    worlds=row['currentWorlds'], roots=len(row['roots']), nodes=row['treeNodes'],
                    materialRedirects=[g for g in row['guards']
                        if g['completed'] and g['input'] != g['output']]))
        timeline.append(dict(id=spec['id'], score=record['score'], plies=record['plies'],
                             decisions=material_rows))
        if record['reason'] == 'King capturable':
            losing_role = 0 if record['score'] == 0 else 1
            loser = dict(spec)
            loser['color'] = spec['color'] if losing_role == 0 else (
                'white' if spec['color'] == 'black' else 'black')
            last = groups[losing_role][-1]
            detail = final_decision(loser, frames, last)
            detail.update(loser='growth' if losing_role == 0 else opponent,
                          opponent=spec['opponent'], anytime=last.get('anytimeSearch'),
                          kingGuard=last.get('kingGuard'), treeNodes=last['treeNodes'],
                          iterations=last['iterations'], inputClock=last['inputClockSeconds'])
            endings.append(detail)
    stats = {}
    for key, rows in streams.items():
        search = [r for r in rows if r['iterations'] > 0]
        stats[key] = dict(decisions=len(rows), sources=dict(Counter(r['source'] for r in rows)),
            zeroCurrentWorlds=sum(r['currentWorlds'] == 0 for r in rows),
            materialRedirects=sum(g['name'] == '_commit_material_check' and g['completed']
                                 and g['input'] != g['output'] for r in rows for g in r['guards']),
            catastropheRedirects=sum(g['name'] == '_catastrophe_prune' and g['completed']
                                    and g['input'] != g['output'] for r in rows for g in r['guards']),
            incompleteOptionalChecks=sum(bool(r['guardIncomplete']) for r in rows),
            retainedChecks=sum(bool((r.get('anytimeSearch') or {}).get('usedCheckedCheckpoint')) for r in rows),
            largeTrees=sum(r['treeNodes'] > 8192 for r in rows),
            requiredKingChecksIncomplete=sum(not r['kingGuard']['completed'] for r in search),
            allDecisionSeconds=distribution([r['decisionSeconds'] for r in rows]),
            searchDecisionSeconds=distribution([r['decisionSeconds'] for r in search]),
            searchBudgetUse=distribution([r['decisionSeconds']/r['budgetSeconds'] for r in search]),
            searchNodes=distribution([r['treeNodes'] for r in search]),
            searchIterations=distribution([r['iterations'] for r in search]),
            searchRoots=distribution([len(r['roots']) for r in search]))
    scores = {}
    for opponent in ('fixed', 'frozen'):
        cell = [g for g in games if g['stage'] == 'population' and g['opponent'] == opponent]
        scores[opponent] = dict(games=len(cell), points=sum(g['score'] for g in cell),
            wins=sum(g['score'] == 1 for g in cell), draws=sum(g['score'] == .5 for g in cell),
            losses=sum(g['score'] == 0 for g in cell),
            byColor={c:dict(games=sum(g['color'] == c for g in cell),
                           points=sum(g['score'] for g in cell if g['color'] == c))
                     for c in ('white', 'black')})
    complete = len(games) == len(plan['games'])
    strength = summary(plan, games) if complete else None
    if complete:
        remote = read(root / 'review.json')
        assert all(remote[k] == v for k, v in strength.items())
    startup = startup_audit(starts, plan['resources']['startupSlots'])
    assert startup['initializations'] == 2 * len(games)
    return dict(passed=True, complete=complete, checkedAt=datetime.now(timezone.utc).isoformat(),
        study=plan['output'], games=len(games), normalGames=sum(g['stage'] == 'population' for g in games),
        scores=scores, strength=strength, telemetry=stats, terminalKingLosses=endings,
        materialTimelines=timeline, starts=startup, pins=pins,
        limitations='Postgame true-board material and attacks diagnose outcomes; they were never decision inputs. '
                     'Root frequencies are sample counts, not calibrated probabilities. Partial scores are not selection evidence.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--partial', action='store_true')
    args = parser.parse_args()
    with compute_slot('read-only closed anytime game audit and private-perspective analysis'):
        result = review(args.plan.resolve(), args.partial)
        save(args.output, result)
        print(json.dumps({k: result[k] for k in ('passed', 'complete', 'games', 'normalGames', 'scores')}))
