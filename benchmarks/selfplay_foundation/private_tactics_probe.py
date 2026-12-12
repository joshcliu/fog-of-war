"""Archived-game audit of current-view certificates; no policy decisions or fits."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, fow_moves, outcome, position_key
from research.selfplay.private import PrivateStream
from research.selfplay.private_tactics import certify


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    assert plan['status']=='registered' and plan['newGames']==plan['policyCalls']==plan['modelUpdates']==0
    for p,h in plan['hashes'].items():assert sha(ROOT/p)==h,p
    (out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
    start=time.monotonic();result=dict(passed=False,checkedAt=datetime.now(timezone.utc).isoformat(),
        planSha256=sha(args.plan),groups={},policyCalls=0,newGames=0,modelUpdates=0,strengthEvidence=False,
        limitations=['All inputs are already inspected development replays, not held-out evidence for a policy.',
          'Certificates prove certain immediate king loss under the private view and supplied legal move.',
          'An uncertified move may still lose to a hidden attacker; no certificate means unknown, not safe.',
          'Counterfactual alternatives use referee truth only after certification for diagnostic accounting.',
          'No alternate move is played; whole-game gain cannot be inferred from these counts.'])
    all_games=all_decisions=all_actions=0
    try:
        review=read(ROOT/plan['review']);assert review['passed']
        for p,h in review['evidenceHashes'].items():assert sha(ROOT/p)==h,p
        for spec in plan['sources']:
            games=read(ROOT/spec['path'])['games'];counts=Counter();examples={};cost=0.
            for game in games:
                side=game[spec['sideKey']];rows={r['ply']:r for r in game[spec['decisionsKey']]}
                streams={True:PrivateStream(True),False:PrivateStream(False)}
                board=FowBoard();repetitions=Counter({position_key(board):1})
                for ply,uci in enumerate(game['moves']):
                    assert outcome(board,repetitions) is None
                    views={s:observation(board,s) for s in streams}
                    events={s:streams[s].observe(views[s]) for s in streams}
                    own=board.turn;event=events[own]
                    assert event.own_turn and set(event.moves)=={m.uci() for m in fow_moves(board)}
                    if own==side:
                        assert rows[ply]['move']==uci
                        before_fen=board.fen(en_passant='fen')
                        begin=time.perf_counter()
                        certificates=[certify(views[side],side,m,event.moves) for m in event.moves]
                        cost+=time.perf_counter()-begin
                        truths={};proofs={c.move:c for c in certificates}
                        for cert in certificates:
                            after=board.copy(stack=False);after.push(chess.Move.from_uci(cert.move))
                            king=after.king(side);assert king is not None
                            actual={chess.square_name(s) for s in after.attackers(not side,king)}
                            # Different code paths: private geometry versus referee attack maps.
                            assert set(cert.attackers)<=actual,(game['seed'],ply,cert)
                            for square,char in enumerate(cert.known_after):
                                if char!='?':assert char==(after.piece_at(square).symbol() if after.piece_at(square) else '-')
                            truths[cert.move]=bool(actual)
                            counts['actions']+=1;counts['certifiedActions']+=cert.certified_loss
                            counts['truthDangerActions']+=bool(actual)
                            counts['uncertifiedTruthDangerActions']+=bool(actual) and not cert.certified_loss
                        assert before_fen==board.fen(en_passant='fen')
                        chosen=proofs[uci];remaining=[m for m in event.moves if not proofs[m].certified_loss]
                        counts['decisions']+=1;counts['chosenCertifiedLoss']+=chosen.certified_loss
                        counts['allActionsCertified']+=not remaining
                        counts['chosenTruthDanger']+=truths[uci]
                        if chosen.certified_loss and remaining:
                            counts['certificateWouldRejectChosen']+=1
                            safe=sum(not truths[m] for m in remaining)
                            counts['rejectedChosenWithSomeTruthSafeAlternative']+=safe>0
                            counts['rejectedChosenWithAllRemainingTruthDanger']+=safe==0
                            counts['remainingAlternativesAtTriggers']+=len(remaining)
                            counts['truthSafeAlternativesAtTriggers']+=safe
                            if 'firstRejectableChoice' not in examples:
                                examples['firstRejectableChoice']=dict(seed=game['seed'],side=side,ply=ply,
                                    privateView=views[side],chosen=uci,certificate=chosen.attackers,
                                    remainingMoves=remaining,truthSafeAlternatives=[m for m in remaining if not truths[m]],
                                    refereeFenForAuditOnly=before_fen,recordedMoves=game['moves'])
                        if truths[uci] and not chosen.certified_loss and 'firstUncertifiedLoss' not in examples:
                            examples['firstUncertifiedLoss']=dict(seed=game['seed'],side=side,ply=ply,chosen=uci,
                                privateView=views[side],refereeFenForAuditOnly=before_fen)
                    streams[own].record_move(uci);board.push(chess.Move.from_uci(uci));repetitions[position_key(board)]+=1
                    if time.monotonic()-start>plan['maximumWallSeconds']:raise TimeoutError('Registered audit wall limit')
                assert list(outcome(board,repetitions))==game['terminal']
                assert board.fen(en_passant='fen')==game['fen']
            counts['games']=len(games);all_games+=len(games);all_decisions+=counts['decisions'];all_actions+=counts['actions']
            result['groups'][spec['id']]=dict(counts=counts,certificateSeconds=cost,examples=examples)
        assert all_games==plan['expectedGames'] and all_decisions==plan['expectedPrivateDecisions']
        result.update(passed=True,games=all_games,decisions=all_decisions,actions=all_actions,
            falseCertificates=0,sourcePinsVerified=len(plan['hashes']))
    except BaseException as error:
        result['error']=repr(error);raise
    finally:
        result['elapsedSeconds']=time.monotonic()-start
        with (out/'report.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='groups'}))


if __name__=='__main__':main()
