"""Descriptive closed-game guard accounting; no engine calls or new policy.

All completed games, both roles and every decision are included. Referee
material is joined only after the original private decision has been recorded.
Changes and material loss are correlated observations, never causal labels.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh.private_safety_review import material, sha


def read(path):
    return json.loads(Path(path).read_text())


def inspect(output):
    progress = read(output / 'progress.json')
    assert progress['games'] and len(progress['attempts']) == len(progress['games'])
    assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in progress['attempts'])
    totals = defaultdict(Counter); buckets = defaultdict(lambda: defaultdict(Counter))
    examples = []; pins = {}; per_game = []
    for game in progress['games']:
        arm, seed, color = (game[k] for k in ('arm', 'seed', 'color'))
        assert game['failure'] is None
        folder = output / f'{arm}-screen-{seed}-{color}' / 'game'; stem = f'{seed}-{color}'
        replay_path = folder / (stem + '.json'); frames = read(replay_path)['frames']
        pins[str(replay_path.relative_to(ROOT))] = sha(replay_path)
        for role, suffix in [('candidate', '-metrics.jsonl'), ('parent', '-opponent-metrics.jsonl')]:
            side = color if role == 'candidate' else ('white' if color == 'black' else 'black')
            path = folder / (stem + suffix); trace = [json.loads(x) for x in path.read_text().splitlines()]
            pins[str(path.relative_to(ROOT))] = sha(path)
            group = arm + ':' + role; counts = Counter()
            for row in trace:
                ply = row['ply']; assert row['move'] == frames[ply + 1]['move']
                counts['decisions'] += 1; counts['source:' + row['source']] += 1
                if row['source'] not in ('search', 'search_checkpoint'):
                    continue
                changes = [g for g in row['guards'] if g['completed'] and g['input'] != g['output']]
                kg = row.get('kingGuard')
                if kg and kg['completed'] and kg['input'] != kg['output']:
                    changes.append(dict(name='final_king_guard', input=kg['input'], output=kg['output']))
                bucket = 'multiple_overrides' if len(changes) > 1 else ('single_override' if changes else 'no_override')
                counts[bucket] += 1; counts['incomplete_optional_guard'] += bool(row['guardIncomplete'])
                for change in changes:
                    counts['changed:' + change['name']] += 1
                metric = buckets[group][bucket]; metric['decisions'] += 1
                metric['incomplete_optional_guard'] += bool(row['guardIncomplete'])
                metric['game_win'] += game['score'] == (1 if role == 'candidate' else 0)
                metric['game_draw'] += game['score'] == .5
                if ply + 2 >= len(frames):
                    metric['no_reply_observed'] += 1; continue
                # Terminal king captures have a different objective from material;
                # count separately instead of calling sacrifices material errors.
                if not all(k in frames[ply + 2]['board'] for k in 'Kk'):
                    metric['king_capture_reply_window'] += 1; continue
                metric['material_reply_windows'] += 1
                before = material(frames[ply]['board'], side)['balance']
                after = material(frames[ply + 2]['board'], side)['balance']
                loss = before - after
                metric['net_material_loss_at_least3'] += loss >= 3
                if loss >= 3 and len(changes) > 1:
                    examples.append(dict(arm=arm, seed=seed, candidateColor=color, role=role,
                        side=side, ply=ply, observation=frames[ply][side], selected=row['move'],
                        nextReply=frames[ply + 2]['move'], changes=changes,
                        materialBalanceBefore=before, materialBalanceAfterReply=after,
                        materialBalanceAfterFourPlies=material(frames[min(ply + 4, len(frames)-1)]['board'], side)['balance'],
                        currentWorlds=row['currentWorlds'], roots=len(row['roots']),
                        eventualSideScore=game['score'] if role == 'candidate' else 1-game['score']))
            totals[group].update(counts)
            per_game.append(dict(arm=arm, seed=seed, candidateColor=color, role=role, counts=dict(counts)))
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), closedGames=len(progress['games']),
        sourceProgressAt=progress['checkedAt'], totals={k: dict(v) for k, v in totals.items()},
        buckets={k: {b: dict(v) for b, v in bs.items()} for k, bs in buckets.items()},
        multipleOverrideMaterialWindows=examples, perGame=per_game,
        evidenceHashes=pins, sourceSha256=sha(__file__), engineCalls=0, newDecisions=0,
        strengthEvidence=False, candidateChanged=False,
        limitations=['Observational development analysis of all closed games, not a new test.',
            'Guard changes occur in selected difficult positions; rates cannot identify the effect of a guard.',
            'Material ignores information and compensation; eventual wins are included.',
            'No alternate action was simulated or assigned an outcome.',
            'Candidate and parent trajectories differ; do not pool these as matched decision pairs.'])


def main():
    p = argparse.ArgumentParser(); p.add_argument('--study', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); args = p.parse_args()
    report = inspect(args.study.resolve())
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps(dict(closedGames=report['closedGames'], totals=report['totals'],
        multipleOverrideMaterialWindows=len(report['multipleOverrideMaterialWindows']), engineCalls=0)))


if __name__ == '__main__':
    main()
