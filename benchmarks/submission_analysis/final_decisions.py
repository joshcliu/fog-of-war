"""Passive final-decision audit: sampled support versus selected action.

No engine, Stockfish, policy change or counterfactual rollout is run. All 72
population games are included, regardless of outcome. Root-sample danger is
an empirical count, not a calibrated probability or a guaranteed escape.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
import referee
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def saved_root_analysis(row, private_observation):
    # No referee truth or game result is available to this function.
    if not row['roots']:
        return dict(category='no_saved_roots', actions=None)
    roots = [referee.FowBoard(fen) for fen in row['roots']]
    side = roots[0].turn
    assert all(b.turn == side and referee.observation(b, side) == private_observation for b in roots)
    legal_sets = [set(m.uci() for m in referee.fow_moves(b)) for b in roots]
    assert all(row['move'] in moves for moves in legal_sets)
    if any(moves != legal_sets[0] for moves in legal_sets):
        return dict(category='different_root_legal_sets', actions=None,
                    rootCount=len(roots), distinctLegalSets=len({tuple(sorted(x)) for x in legal_sets}))
    counts = {}
    for uci in sorted(legal_sets[0]):
        move = chess.Move.from_uci(uci)
        danger = 0
        for root in roots:
            child = root.copy(stack=False)
            child.push(move)
            king = child.king(side)
            assert king is not None
            attacked = child.is_attacked_by(not side, king)
            # Independent explicit capture-move enumeration, including pinned
            # attackers that orthodox chess would forbid from moving.
            captured = any(reply.to_square == king for reply in referee.fow_moves(child))
            assert attacked == captured
            danger += attacked
        counts[uci] = danger
    chosen = counts[row['move']]
    minimum = min(counts.values())
    if chosen == 0:
        category = 'chosen_zero_sampled_danger'
    elif minimum == 0:
        category = 'zero_sampled_danger_alternative'
    elif chosen == minimum:
        category = 'chosen_minimum_positive_sampled_danger'
    else:
        category = 'lower_positive_sampled_danger_alternative'
    return dict(category=category, actions=counts, rootCount=len(roots), chosenDanger=chosen,
                minimumDanger=minimum, minimumActions=[m for m,n in counts.items() if n==minimum])


def guard_analysis(row):
    guard = row.get('kingGuard') or {}
    counts = guard.get('counts') or {}
    if not guard.get('completed') or row['move'] not in counts:
        return dict(available=False, completed=guard.get('completed'), reason=guard.get('reason'))
    eligible = {move: danger/total for move,(total,danger) in counts.items() if total}
    if row['move'] not in eligible:
        return dict(available=False, reason='No examined worlds for chosen move')
    minimum = min(eligible.values())
    return dict(available=True, worlds=guard.get('worlds'), chosen=eligible[row['move']],
                minimum=minimum, minimumActions=[m for m,v in eligible.items() if v==minimum],
                input=guard.get('input'), output=guard.get('output'), changed=guard.get('changed'),
                sampledValues=guard.get('values'), counts=counts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    def timeout(*_):
        raise TimeoutError('Registered passive audit wall limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():
                assert sha(ROOT/name)==digest, name
            records = []
            for name in plan['gameFolders']:
                folder = ROOT/name
                assert read(folder/'audit.json')['passed']
                summary = read(folder/'summary.json')
                replay = read(folder/'replay.json')
                rows = [json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
                assert rows
                final = rows[-1]
                ply = final['ply']
                side = summary['color']=='white'
                private = replay['frames'][ply]['white' if side else 'black']
                sampled = saved_root_analysis(final, private)
                guard = guard_analysis(final)
                # Only after the private/root analysis: independently reconstruct
                # the actual board for descriptive annotations and rule checks.
                board = referee.FowBoard()
                for frame in replay['frames'][:ply+1]:
                    if frame['ply']:
                        board.push_uci(frame['move'])
                    assert frame['white']==referee.observation(board, True)
                    assert frame['black']==referee.observation(board, False)
                assert board.turn==side
                assert final['move']==replay['frames'][ply+1]['move']
                truth_present = sum(referee.FowBoard(fen).board_fen()==board.board_fen() for fen in final['roots'])
                board.push_uci(final['move'])
                actual_danger = board.is_attacked_by(not side, board.king(side))
                values = {'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}
                material = sum(values[p.symbol().lower()]*(1 if p.color==side else -1) for p in board.piece_map().values())
                records.append(dict(id=summary['id'], opponent=summary['opponent'], score=summary['score'],
                    ply=ply, move=final['move'], source=final['source'], currentWorlds=final['currentWorlds'],
                    coverage=(final.get('snapshot') or {}).get('coverage'), privateObservation=private,
                    rootAnalysis=sampled, independentGuard=guard, commits=final.get('commits'),
                    policyAction=final.get('policyAction'), guardIncomplete=final.get('guardIncomplete'),
                    actualDangerPosthoc=actual_danger, actualPlacementRootsPosthoc=truth_present,
                    materialAfterMovePosthoc=material, anyEmergency=sum(r['source']=='emergency' for r in rows),
                    replay=str((folder/'replay.json').relative_to(ROOT))))
            assert len(records)==72
            totals = {}
            for label,predicate in [('all',lambda r:True),('wins',lambda r:r['score']==1),
                                    ('draws',lambda r:r['score']==.5),('losses',lambda r:r['score']==0)]:
                group=[r for r in records if predicate(r)]
                totals[label]=dict(games=len(group),categories=dict(Counter(r['rootAnalysis']['category'] for r in group)),
                    actualDanger=sum(r['actualDangerPosthoc'] for r in group),
                    noSampledDangerButActual=sum(r['actualDangerPosthoc'] and r['rootAnalysis']['category']=='chosen_zero_sampled_danger' for r in group),
                    guardZeroAlternative=sum(r['independentGuard'].get('available',False) and r['independentGuard']['chosen']>0 and r['independentGuard']['minimum']==0 for r in group))
            for name,digest in plan['hashes'].items():
                assert sha(ROOT/name)==digest, name
            result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),summary=totals,games=records,
                        descriptiveOnly=True,truthOnlyPosthoc=True,sampledCountsAreNotProbabilities=True,
                        newPolicy=False,modelTrained=False,strengthEvidence=False,defaultChanged=False)
            (out/'review.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps(totals,indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n')
        raise
    finally:
        signal.alarm(0)


if __name__=='__main__':
    main()
