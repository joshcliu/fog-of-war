"""Keep every scored result and audit failure visible; describe private decisions."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation,fow_moves,position_key,outcome
import chess
from benchmarks.misty_tactical_refresh.private_safety_review import material,slice_at
from benchmarks.misty_tactical_refresh.decision_review import decision

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    plan=read(sys.argv[1])
    for path,h in plan['hashes'].items():assert sha(ROOT/path)==h,path
    progress=read(ROOT/plan['progressSnapshot']);base=ROOT/plan['sourceOutput'];records=[]
    for game in progress['games']:
        label=f"{game['arm']}-screen-{game['seed']}-{game['color']}";folder=base/label/'game'
        replay=read(folder/game['replay']);frames=replay['frames'];audit=read(folder/'audit.json')
        board=FowBoard();repetitions=Counter({position_key(board):1})
        for i,frame in enumerate(frames):
            if i:
                assert outcome(board,repetitions) is None
                move=chess.Move.from_uci(frame['move']);assert move in fow_moves(board)
                board.push(move);repetitions[position_key(board)]+=1
            assert frame['ply']==i
            assert frame['board']==''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
            assert frame['white']==observation(board,True) and frame['black']==observation(board,False)
        assert outcome(board,repetitions)==(game['result'],game['reason'])
        score=.5 if game['result']=='1/2-1/2' else float(game['result']==('1-0' if game['color']=='white' else '0-1'))
        assert score==game['score']
        sides={}
        stem=f"{game['seed']}-{game['color']}"
        for role,suffix in [('candidate','-metrics.jsonl'),('parent','-opponent-metrics.jsonl')]:
            rows=[json.loads(s) for s in (folder/(stem+suffix)).read_text().splitlines()]
            side=game['color'] if role=='candidate' else ('black' if game['color']=='white' else 'white')
            assert [r['ply'] for r in rows]==list(range(int(side=='black'),game['plies'],2))
            errors=[];windows=[]
            for row in rows:
                ply=row['ply'];assert row['move']==frames[ply+1]['move']
                assert row['endpoint']==row['snapshot']['endpoint']==ply
                assert row['digest']==row['snapshot']['digest']
                try:decision(row)
                except (AssertionError,KeyError,ValueError) as e:errors.append(dict(error=repr(e),privateDecision=slice_at(row,frames,side)))
                if ply+2<len(frames):
                    before=material(frames[ply]['board'],side);after=material(frames[ply+2]['board'],side)
                    if after['balance']<=before['balance']-3:
                        windows.append(dict(privateDecision=slice_at(row,frames,side),before=before,afterReply=after,opponentReply=frames[ply+2]['move']))
            empties=[r['ply'] for r in rows if r['currentWorlds']==0]
            sides[role]=dict(decisions=len(rows),sources=dict(Counter(r['source'] for r in rows)),
                emptyBeliefPlies=empties,contractFailures=errors,materialLossWindows=windows,
                finalDecision=slice_at(rows[-1],frames,side),finalMaterial=material(frames[-1]['board'],side))
        records.append(dict(arm=game['arm'],seed=game['seed'],color=game['color'],points=score,
            plies=game['plies'],reason=game['reason'],auditPassed=audit['passed'],
            protocolErrors=audit['protocolErrors'],candidateForfeits=audit['candidateForfeits'],
            opponentForfeits=audit['opponentForfeits'],**sides))
    result=dict(replayAndScoreAuditPassed=True,cohortClean=all(r['auditPassed'] for r in records),
        completedGames=len(records),partial=True,records=records,
        totals={arm:dict(games=sum(r['arm']==arm for r in records),points=sum(r['points'] for r in records if r['arm']==arm)) for arm in ['a','b','ab']},
        engineCalls=0,modelCalls=0,promotion=False,
        limitation='Every ledger-closed result included, including contract failures. Referee truth is used after decisions only. Root placement is sampled coverage, not full-belief truth membership. Partial results do not select a candidate.')
    with (ROOT/plan['output']).open('x') as h:json.dump(result,h,indent=2);h.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))
if __name__=='__main__':main()
