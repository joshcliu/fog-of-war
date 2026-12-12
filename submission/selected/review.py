"""Independent replay/accounting review of the frozen release population check.

No actor or evaluator runs. Referee truth is read only after the game to verify
legality and describe results. Scores are never fed back into package selection.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(games):
    pairs=defaultdict(list)
    for g in games: pairs[g['seed']].append(g['score'])
    assert len(pairs)==12 and all(len(x)==2 for x in pairs.values())
    values=[sum(x)/2 for _,x in sorted(pairs.items())]
    rng=random.Random(101230001)
    draws=sorted(sum(rng.choices(values,k=12))/12 for _ in range(20000))
    return [draws[499],draws[19499]]


def main():
    import chess
    import referee
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];gate=read(out/'gate.json')
    assert gate['completed'] and gate['releaseIntegrityPassed'] and not gate['newlyImprovedPolicy']
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')
    for name,digest in plan['hashes'].items(): assert sha(ROOT/name)==digest,name
    archive=ROOT/'dist/fogitos-v5.zip'
    assert sha(archive)==plan['archiveSha256']
    with zipfile.ZipFile(archive) as package:
        assert (out/'package/package-manifest.json').read_bytes()==package.read('package-manifest.json')
    for name,item in read(out/'package/package-manifest.json')['files'].items():
        assert sha(out/'package'/name)==item['sha256'],name
    all_games=[];evidence=[];counter=Counter();maxima=defaultdict(float)
    for spec in plan['games']:
        folder=out/spec['id']/'game';game=read(folder/'summary.json');r=read(folder/'replay.json')
        audit=read(folder/'audit.json');assert audit['passed']
        assert not r.get('failedSide') and r['result'] in ('1-0','0-1','1/2-1/2')
        for k in spec: assert game[k]==spec[k]
        score=.5 if r['result']=='1/2-1/2' else float(r['result']==('1-0' if spec['color']=='white' else '0-1'))
        assert game['score']==score and game['result']==r['result'] and game['reason']==r['reason']
        board=referee.FowBoard();counts=Counter([referee.position_key(board)])
        frames=r['frames'];assert game['plies']==len(frames)-1
        for ply,frame in enumerate(frames):
            assert frame['ply']==ply
            if ply:
                m=chess.Move.from_uci(frame['move']);assert m in referee.fow_moves(board)
                board.push(m);counts[referee.position_key(board)]+=1
            assert frame['white']==referee.observation(board,True)
            assert frame['black']==referee.observation(board,False)
            assert frame['board']==''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
            if ply:
                before=frames[ply-1];side=(ply-1)%2;increment=plan['clocks'][spec['stage']]['increment']
                assert frame['clocks'][side]>0
                assert before['clocks'][side]+increment>=frame['clocks'][side]-1e-6
                assert before['clocks'][1-side]==frame['clocks'][1-side]
        assert referee.outcome(board,counts)==(r['result'],r['reason'])
        rows=[json.loads(s) for s in (folder/'candidate.jsonl').read_text().splitlines()]
        start=0 if spec['color']=='white' else 1;plies=list(range(start,len(frames)-1,2))
        assert len(rows)==len(plies)
        for row,ply in zip(rows,plies):
            assert row['ply']==ply and row['move']==frames[ply+1]['move']
            assert row['arenaLogging']['droppedRecords']==0
            counter[spec['stage']+'Decisions']+=1
            counter[spec['stage']+'EmptyBeliefDecisions']+=row['currentWorlds']==0
            counter[spec['stage']+'EmergencyDecisions']+=row['source']=='emergency'
            counter[spec['stage']+'InterruptedGuards']+=row['guardIncomplete']
            maxima['decisionSeconds']=max(maxima['decisionSeconds'],row['decisionSeconds'])
            maxima['loggingSeconds']=max(maxima['loggingSeconds'],row['arenaLogging']['seconds'])
        maxima['botRssBytes']=max(maxima['botRssBytes'],audit['maxBotRssBytes'])
        all_games.append(game)
        if spec['stage']=='population' and rows:
            # Descriptive post-game inventory, not a threshold used in selection.
            latest=rows[-1];frame=frames[latest['ply']];color=spec['color'];other='black' if color=='white' else 'white'
            material=lambda text,white:sum({'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}.get(c.lower(),0) for c in text if c.isalpha() and c.isupper()==white)
            evidence.append(dict(id=spec['id'],score=score,opponent=spec['opponent'],plies=game['plies'],reason=game['reason'],
                emergencyDecisions=sum(row['source']=='emergency' for row in rows),
                emptyBeliefDecisions=sum(row['currentWorlds']==0 for row in rows),
                finalOwnDecision=dict(ply=latest['ply'],move=latest['move'],source=latest['source'],
                    currentWorlds=latest['currentWorlds'],searchRoots=len(latest['roots']),
                    rootMoves=latest.get('commits'),privateObservation=frame[color],
                    materialDifferencePosthoc=material(frame['board'],color=='white')-material(frame['board'],color!='white')),
                replay=str((folder/'replay.json').relative_to(ROOT))))
    totals={}
    for opponent in plan['opponents']:
        games=[g for g in all_games if g['stage']=='population' and g['opponent']==opponent]
        assert len(games)==24 and sum(g['color']=='white' for g in games)==12
        total=dict(games=24,points=sum(g['score'] for g in games),wins=sum(g['score']==1 for g in games),
            draws=sum(g['score']==.5 for g in games),losses=sum(g['score']==0 for g in games),forfeits=0)
        assert total==gate['results'][opponent]
        totals[opponent]=dict(**total,pairedBootstrap95=interval(games))
    result=dict(passed=True,gameCount=len(all_games),results=totals,counters=dict(counter),maxima=dict(maxima),
        integrity=True,evidence=evidence,sourcePins=len(plan['hashes']),runtimePins=len(read(out/'inputs-before.json')),
        archiveSha256=plan['archiveSha256'],reviewerSha256=sha(Path(__file__)),
        comparisonIsFreshValidationNotNewPolicy=True,noNewPromotion=True,arenaUpload=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='evidence'},indent=2))


if __name__=='__main__': main()
