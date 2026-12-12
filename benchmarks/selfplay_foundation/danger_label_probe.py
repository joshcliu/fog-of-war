"""Local passive target audit on fixed replays; no policy or optimizer calls."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def save(path,value):
    with path.open('x') as handle:json.dump(value,handle,indent=2);handle.write('\n')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan);assert plan['status']=='registered'
    assert plan['compute']=='local-passive-replay' and chess.__version__==plan['chessVersion']
    with (ROOT/'results/.compute-slot.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError('Requires parent compute lock')
    output=ROOT/plan['output'];output.mkdir(exist_ok=False);save(output/'protocol.json',plan)
    started=time.monotonic();reports={}
    try:
        for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
        review=read(ROOT/plan['review']);assert review['passed']
        for path,digest in review['evidenceHashes'].items():assert sha(ROOT/path)==digest,path
        for spec in plan['sources']:
            data=read(ROOT/spec['path']);counts=Counter();rows=[];annotation_seconds=0.
            for game in data['games']:
                side=game[spec['sideKey']];points=game[spec['pointsKey']]
                chosen={row['ply']:row for row in game[spec['decisionsKey']]}
                board=FowBoard();tracker=ObservationTracker(side)
                for ply,uci in enumerate(game['moves']):
                    if time.monotonic()-started>plan['maximumWallSeconds']:raise TimeoutError('Passive annotation bound')
                    tracker.observe(observation(board,side));move=chess.Move.from_uci(uci)
                    if board.turn==side:
                        assert ply in chosen and chosen[ply]['move']==uci
                        actions=tuple(sorted(m.uci() for m in tracker.legal_moves()))
                        before=board.fen(en_passant='fen'),tuple(board.move_stack)
                        begin=time.monotonic();labels=king_danger_targets(board,actions)
                        annotation_seconds+=time.monotonic()-begin
                        assert (board.fen(en_passant='fen'),tuple(board.move_stack))==before
                        # Independent referee path validates every counterfactual label.
                        for action,label in zip(actions,labels,strict=True):
                            counterfactual=board.copy(stack=False);counterfactual.push_uci(action)
                            terminal=outcome(counterfactual,Counter({position_key(counterfactual):1}))
                            assert label==int(terminal is not None and terminal[1]=='King capturable')
                        dangerous=sum(labels);selected=labels[actions.index(uci)]
                        expected=int(ply==len(game['moves'])-1 and points==0 and game['terminal'][1]=='King capturable')
                        assert selected==expected
                        counts.update(decisions=1,actions=len(actions),dangerousActions=dangerous,
                            safeActions=len(actions)-dangerous,mixedDecisions=0<dangerous<len(actions),
                            allSafeDecisions=dangerous==0,allDangerousDecisions=dangerous==len(actions),
                            chosenDangerous=selected,chosenDangerousWithSafeAlternative=selected and dangerous<len(actions))
                        rows.append(dict(seed=game['seed'],white=side,ply=ply,actions=len(actions),
                            dangerousActions=dangerous,chosenDangerous=selected,
                            privateHistorySha256=chosen[ply]['privateHistorySha256']))
                        tracker.record_move(move)
                    board.push(move)
                assert board.fen(en_passant='fen')==game['fen']
                counts['games']+=1
            report=dict(counts,annotationSeconds=annotation_seconds,
                annotationSecondsPerDecision=annotation_seconds/counts['decisions'],records=rows)
            save(output/(spec['id']+'.json'),report);reports[spec['id']]={k:v for k,v in report.items() if k!='records'}
        total=Counter()
        for r in reports.values():
            for key,value in r.items():
                if isinstance(value,int):total[key]+=value
        assert total['games']==plan['expectedGames'] and total['decisions']==plan['expectedPrivateDecisions']
        assert total['dangerousActions']+total['safeActions']==total['actions']
        elapsed=time.monotonic()-started;assert elapsed<=plan['maximumWallSeconds']
        report=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),host=os.uname().nodename,
            totals=dict(total),groups=reports,elapsedSeconds=elapsed,policyCalls=0,newGames=0,
            modelUpdates=0,strengthEvidence=False,
            targetGenerationSeconds=sum(r['annotationSeconds'] for r in reports.values()),
            interpretation='Existing replay labels and local generation cost only. No learned head, full PPO integration, CPU/GPU throughput equivalence, or strength improvement.')
        save(output/'gate.json',report);print(json.dumps({k:v for k,v in report.items() if k!='groups'},indent=2))
    except BaseException as error:
        save(output/'failure.json',dict(passed=False,error=repr(error),closedGroups=reports));raise


if __name__=='__main__':main()
