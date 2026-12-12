"""Pure closed-log accounting, using the earlier material-survey convention.

No engine/referee execution, candidate decisions, models or new games. Full
boards are used for retrospective labels only, never a playing policy.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_catastrophe_shortcircuit.material_survey import (
    material,fen_squares,square,sha,read,VALUES)


def run(base,review,output,input_protocol):
    assert not output.exists() and read(review)['passed']
    for name,digest in read(input_protocol)['hashes'].items():
        assert sha(ROOT/name)==digest,name
    summary=read(base/'screen-summary.json');games=[]
    for opponent,cohort in summary['games'].items():
        assert len(cohort)==24
        for game in cohort:
            rp=base/game['replay'];mp=rp.with_name(rp.stem+'-metrics.jsonl')
            frames=read(rp)['frames'];rows=[json.loads(l) for l in mp.read_text().splitlines()]
            events=[]
            for row in rows:
                p=row['ply']
                if p+2>=len(frames):continue
                before,own,reply=frames[p:p+3];side=game['color']
                start=material(before['board'],side)
                delta=material(reply['board'],side)-start
                if delta>-300:continue
                origin,target=square(reply['move'][:2]),square(reply['move'][2:4])
                attacker=own['board'][origin];victim=own['board'][target]
                guard=row.get('kingGuard') or {}
                events.append(dict(ply=p,move=own['move'],reply=reply['move'],
                    beforeMaterialCp=start,twoPlyDeltaCp=delta,
                    fourPlyDeltaCp=material(frames[p+4]['board'],side)-start if p+4<len(frames) else None,
                    victim=victim,attacker=attacker,opponentPromotion=len(reply['move'])==5,
                    movingPieceCaptured=own['move'][2:4]==reply['move'][2:4],
                    previouslyVisible=before[side][origin]==attacker,
                    rootAttackerPresence=[sum(fen_squares(f)[origin]==attacker for f in row['roots']),len(row['roots'])],
                    source=row['source'],worlds=row['currentWorlds'],
                    complete=row['enumerationComplete'],truncated=row['truncated'],
                    guardIncomplete=row['guardIncomplete'],guards=row['guards'],
                    value=guard.get('values',{}).get(row['move']),
                    privateObservation=before[side]))
            games.append(dict(opponent=opponent,seed=game['seed'],color=game['color'],
                score=game['score'],events=events,inputHashes={str(p.relative_to(ROOT)):sha(p) for p in (rp,mp)}))
    assert len(games)==120
    groups={}
    for label,score in [('loss',0),('draw',.5),('win',1)]:
        es=[e for g in games if g['score']==score for e in g['events']]
        persistent=[e for e in es if e['fourPlyDeltaCp'] is not None and e['fourPlyDeltaCp']<=-300]
        groups[label]=dict(events=len(es),recoveredByFourPlies=sum(e['fourPlyDeltaCp'] is not None and e['fourPlyDeltaCp']>=0 for e in es),
            persistentEvents=len(persistent),persistentEmergency=sum(e['source']=='emergency' for e in persistent),
            persistentGuardIncomplete=sum(e['guardIncomplete'] for e in persistent),
            persistentAttackerVisible=sum(e['previouslyVisible'] for e in persistent),
            persistentPromotionReplies=sum(e['opponentPromotion'] for e in persistent),
            persistentAttackerInAnyRoot=sum(e['rootAttackerPresence'][0]>0 for e in persistent))
    result=dict(games=games,groups=groups,newGames=0,strengthEvidence=False,
        sourceSha256=sha(Path(__file__)),accountingSourceSha256=sha(Path(__file__).parents[1]/'misty_catastrophe_shortcircuit/material_survey.py'),
        independentReview=str(review.relative_to(ROOT)),reviewSha256=sha(review),pieceValues=VALUES,
        limitation='Same >=300cp two/four-ply material accounting convention as earlier survey. Not an exchange verdict or causal blunder label. Attacker identity at its eventual origin is not proof of legal attack or calibrated likelihood. No original guard sample is reconstructed.')
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(groups,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True)
    p.add_argument('--review',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--input-protocol',type=Path,required=True)
    a=p.parse_args();run(a.source.resolve(),a.review.resolve(),a.output.resolve(),a.input_protocol.resolve())
