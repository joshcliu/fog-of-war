"""Descriptive replay postmortem; no controller or move-selection changes.

Inspect both players in a fixed closed prefix. Referee truth labels alternatives
after the historical decision; it is never passed to any playing policy.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save


def read(path):
    return json.loads(Path(path).read_text())


def analyze(plan):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key

    games = []
    totals = {role: Counter() for role in ('candidate', 'parent')}
    for case in plan['cases']:
        replay = read(ROOT/case['replay'])
        assert not replay.get('failedSide') and not replay['warnings']
        metrics = {role: [json.loads(s) for s in (ROOT/case[role+'Metrics']).read_text().splitlines()]
                   for role in totals}
        by_ply = {rows[-1]['ply']: role for role, rows in metrics.items()}
        assert len(by_ply) == 2
        board = FowBoard()
        counts = Counter({position_key(board): 1})
        terminal_decisions = {}
        for ply, frame in enumerate(replay['frames']):
            if ply:
                action = chess.Move.from_uci(frame['move'])
                assert action in fow_moves(board)
                board.push(action)
                counts[position_key(board)] += 1
            text = ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
            assert text == frame['board']
            if ply not in by_ply:
                continue
            role = by_ply[ply]
            row = metrics[role][-1]
            color = case['color'] if role == 'candidate' else ('black' if case['color'] == 'white' else 'white')
            assert board.turn == (color == 'white')
            assert observation(board, board.turn) == frame[color]
            assert replay['frames'][ply+1]['move'] == row['move']
            own_win = '1-0' if board.turn else '0-1'
            other_win = '0-1' if board.turn else '1-0'
            guard = row.get('kingGuard') or {}
            actions = []
            for move in sorted(fow_moves(board), key=lambda m: m.uci()):
                child = board.copy(stack=False)
                child.push(move)
                seen = counts.copy()
                seen[position_key(child)] += 1
                terminal = outcome(child, seen)
                actions.append(dict(move=move.uci(), result=terminal,
                                    immediateLoss=bool(terminal and terminal[0] == other_win),
                                    immediateWin=bool(terminal and terminal[0] == own_win),
                                    recordedRisk=guard.get('counts', {}).get(move.uci()),
                                    recordedValue=guard.get('values', {}).get(move.uci())))
            chosen = next(action for action in actions if action['move'] == row['move'])
            nonlosing = [action['move'] for action in actions if not action['immediateLoss']]
            selected_risk = chosen['recordedRisk']
            minimum = min((a['recordedRisk'][1]/a['recordedRisk'][0] for a in actions
                           if a['recordedRisk'] and a['recordedRisk'][0]), default=None)
            previous_same_private = [f['ply'] for f in replay['frames'][:ply]
                                     if f['ply']%2 == ply%2 and f[color] == frame[color]]
            terminal_decisions[role] = dict(
                color=color, ply=ply, move=row['move'], source=row['source'],
                privateObservation=frame[color], currentWorlds=row['currentWorlds'],
                enumerationComplete=row['enumerationComplete'], truncated=row['truncated'],
                clockSeconds=row['inputClockSeconds'], guardCompleted=guard.get('completed', False),
                guardIncomplete=row['guardIncomplete'], selectedRisk=selected_risk,
                minimumRecordedRisk=minimum, selectedValue=chosen['recordedValue'],
                originalImmediateLoss=chosen['immediateLoss'], noImmediateEscape=not nonlosing,
                actualNonlosingActions=nonlosing, actions=actions,
                previousSamePrivateObservation=previous_same_private)
        assert outcome(board, counts) == (replay['result'], replay['reason'])
        result = replay['result']
        point = .5 if result == '1/2-1/2' else float(result == ('1-0' if case['color'] == 'white' else '0-1'))
        for role, rows in metrics.items():
            totals[role].update(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                                incompleteGuards=sum(r['guardIncomplete'] for r in rows),
                                finishedEmpty=sum(r['currentWorlds'] == 0 and r['enumerationComplete'] for r in rows),
                                unfinishedEmpty=sum(r['currentWorlds'] == 0 and not r['enumerationComplete'] for r in rows))
        games.append(dict(id=case['id'], points=point, reason=replay['reason'], plies=len(replay['frames'])-1,
                          terminalDecisions=terminal_decisions))
    losses = [g for g in games if g['points'] == 0]
    return dict(passed=True, games=len(games), points=sum(g['points'] for g in games),
                candidateLosses=len(losses), candidateLossFinalSources=dict(Counter(
                    g['terminalDecisions']['candidate']['source'] for g in losses)),
                candidateLossesWithNoImmediateEscape=sum(g['terminalDecisions']['candidate']['noImmediateEscape'] for g in losses),
                telemetryTotals=totals, records=games,
                usedRefereeTruth=True, truthUsedForDecisions=False, newGames=0, candidateModified=False,
                limitations='Fixed historical one-ply alternatives only. A nonlosing action is not a saved game or winning strategy. '
                            'Retained support counts and sampled risk are not calibrated posterior probabilities. '
                            'Different trajectories prevent causal attribution of telemetry differences. No selection from this prefix.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    plan = read(args.plan)
    if args.check:
        result = analyze(plan)
        save(ROOT/plan['output']/'audit.json', result)
        print(json.dumps({k:v for k,v in result.items() if k not in ('records', 'limitations')}))
        return
    with locked_job(args.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--check'],
                plan['wallSeconds']-10)


if __name__ == '__main__':
    main()
