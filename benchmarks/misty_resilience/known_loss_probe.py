"""Replay the existing emergency policy on one known loss; no changed bot."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def check(plan, out):
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_resilience.emergency import choose
    wire, own = private_fixture(ROOT/plan['replay'], plan['side'])
    history = PrivateHistory(plan['side'] == 'white'); recent = deque(maxlen=12)
    metric = next(json.loads(line) for line in (ROOT/plan['metrics']).read_text().splitlines()
                  if json.loads(line)['ply'] == plan['ply'])
    for ply in range(plan['ply']+1):
        history.accept(wire[ply])
        if ply-1 in own:
            recent.append(own[ply-1])
    assert history.ply == metric['endpoint'] == plan['ply'] and metric['source']=='emergency'
    legal = history.legal_moves(); start = time.monotonic()
    selected, report = choose(history, legal, recent,
                              end=start+min(.02,.02*metric['budgetSeconds']))
    elapsed = time.monotonic()-start
    assert selected in legal and report['completed'] and elapsed <= .045
    policy = dict(ply=plan['ply'], privateObservation=history.current, original=metric['move'],
                  selected=selected.uci(), seconds=elapsed, report=report,
                  usedRefereeTruth=False, context='Existing policy on recorded private prefix; known development case')
    save(out/'selection.json', policy)
    seal = sha(out/'selection.json'); save(out/'selection-seal.json', dict(sha256=seal))

    # Only after sealing the old policy's output, read full boards for a separate
    # one-ply audit. Never feed these results back into selection.
    replay = json.loads((ROOT/plan['replay']).read_text()); board = FowBoard()
    for frame in replay['frames'][1:plan['ply']+1]:
        move = chess.Move.from_uci(frame['move']); assert move in fow_moves(board); board.push(move)
    assert observation(board, history.side) == history.current
    cases = []
    for move in sorted(fow_moves(board), key=lambda m:m.uci()):
        after=board.copy(stack=False); after.push(move)
        own_king, enemy_king = after.king(history.side), after.king(not history.side)
        # Any directly captured enemy king wins first. Otherwise test the
        # opponent's immediate royal capture, without inventing a full game.
        attackers = list(after.attackers(not history.side, own_king)) if own_king is not None and enemy_king is not None else []
        cases.append(dict(move=move.uci(), immediateKingLoss=enemy_king is not None and (own_king is None or bool(attackers)),
                          attackers=[dict(square=chess.square_name(s),piece=after.piece_at(s).symbol(),
                                          visibleBefore=history.current[s]!='?') for s in attackers]))
    assert sha(out/'selection.json') == seal
    saved = {case['move']:case for case in cases}
    save(out/'audit.json', dict(passed=True, original=saved[metric['move']], alternative=saved[selected.uci()],
         actualSafeActions=[r['move'] for r in cases if not r['immediateKingLoss']], allActions=cases,
         postDecisionTruthOnly=True, newGames=0, strengthEvidence=False, controllerChanged=False,
         limitation='One already-known position on the historical path. Avoiding immediate loss is not a saved game; the alternate policy would have changed earlier play.'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--check',action='store_true');args=parser.parse_args()
    plan=json.loads(args.plan.read_text());out=ROOT/plan['output']
    if args.check:check(plan,out);return
    with locked_job(args.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--check'],plan['wallSeconds']-10)


if __name__=='__main__':main()
