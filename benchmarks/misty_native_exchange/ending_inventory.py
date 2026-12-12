"""Read-only retrospective inventory of an already audited, closed cohort.

Standard-library file inspection only: no native modules, engines, simulations,
training or new game decisions. Referee material counts stay in the report;
exports contain only recorded private observations, own moves and sampled roots.
"""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'results/macos-native-exchange-screen-2026-11-06-v1'
REVIEW=ROOT/'results/macos-native-exchange-screen-review-2026-11-06-v1/audit.json'
OUT=ROOT/'results/native-exchange-loss-inspection-2026-11-06'


def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2)+'\n')


def material(board,side):
    weights={'p':1,'n':3,'b':3,'r':5,'q':9}
    white=sum(weights.get(p.lower(),0)*(1 if p.isupper() else -1) for p in board)
    return white if side=='white' else -white


def risk(row):
    guard=row.get('kingGuard') or {};n=guard.get('worlds',0)
    # Native count tuple is [boardsUsed, dangerousBoards], verified in the
    # original preflight and runtime. Zero-danger actions must remain present.
    rates={m:v[1]/v[0] for m,v in guard.get('counts',{}).items() if n and v[0]==n}
    assert all(0<=v<=1 for v in rates.values())
    return rates


def main():
    review=read(REVIEW);assert review['passed'] and review['scores']['completedGames']==24
    assert not review['targetGatePassed']
    OUT.mkdir(parents=True,exist_ok=False)
    inputs={str(REVIEW.relative_to(ROOT)):sha(REVIEW),
            str(Path(__file__).relative_to(ROOT)):sha(Path(__file__))}
    losses=[];colors=defaultdict(lambda:dict(games=0,points=0.));exports=[]
    # Explicit post-hoc development anchors; all losses are inventoried first.
    anchors={'screen-72340109-white':[98,100,102],
             'screen-72340112-white':[108,110,112]}
    for game in review['games']:
        spec=game['spec'];label=f"{spec['stage']}-{spec['seed']}-{spec['color']}";folder=BASE/label
        for name,digest in game['inputHashes'].items():
            path=folder/name;assert sha(path)==digest,path
            inputs[str(path.relative_to(ROOT))]=digest
        summary=read(folder/'summary.json')
        colors[spec['color']]['games']+=1;colors[spec['color']]['points']+=summary['score']
        if summary['score']!=0:continue
        rows=[json.loads(s) for s in (folder/'candidate.jsonl').read_text().splitlines()]
        replay=read(folder/'replay.json');last=rows[-1];rates=risk(last)
        assert rates and last['move'] in rates
        tail=0
        for row in reversed(rows):
            values=risk(row)
            if values and min(values.values())>0:tail+=1
            else:break
        losses.append(dict(game=label,color=spec['color'],plies=summary['plies'],
            reason=summary['reason'],emergencies=sum(r['source']=='emergency' for r in rows),
            finalPly=last['ply'],finalMove=last['move'],source=last['source'],
            currentWorlds=last['currentWorlds'],enumerationComplete=last['enumerationComplete'],
            sampleWorlds=last['kingGuard']['worlds'],selectedRisk=rates[last['move']],
            minimumRisk=min(rates.values()),zeroRiskActions=[m for m,v in rates.items() if v==0],
            finalConsecutiveAllRiskDecisions=tail,
            materialBeforeFinalDecisionAuditOnly=material(replay['frames'][last['ply']]['board'],spec['color']),
            finalOptionalChecks=last['guards'],candidateHash=sha(folder/'candidate.jsonl'),
            replayHash=sha(folder/'replay.json')))
        for ply in anchors.get(label,[]):
            row=next(r for r in rows if r['ply']==ply)
            name=f'{label}-ply{ply}'
            feature=dict(id=name,color=spec['color'],endpoint=ply,
                observations=[f[spec['color']] for f in replay['frames'][:ply+1]],
                ownMoves={str(i):replay['frames'][i+1]['move'] for i in range(ply)
                    if i%2==(0 if spec['color']=='white' else 1)},
                roots=row['roots'],originSnapshot=row['snapshot'],
                privateInputsOnly=True,rerootedCurrentSample=True,
                origin=dict(game=label,ply=ply,candidateSha256=sha(folder/'candidate.jsonl')),
                limitations='Post-hoc development export; replay/compatibility not re-executed in this inventory. No held-out or strength claim.')
            dest=OUT/(name+'.json');save(dest,feature)
            exports.append(dict(id=name,path=str(dest.relative_to(ROOT)),sha256=sha(dest),
                roots=len(feature['roots']),historicalMove=row['move']))
    counts=dict(losses=len(losses),lossesWithAnyEmergency=sum(r['emergencies']>0 for r in losses),
        lossesWithFinalZeroRiskAlternative=sum(bool(r['zeroRiskActions']) for r in losses),
        lossesWithMinimumRiskFinalMove=sum(r['selectedRisk']==r['minimumRisk'] for r in losses),
        lossesMaterialBehindAtFinalDecision=sum(r['materialBeforeFinalDecisionAuditOnly']<0 for r in losses),
        lossesWithBothFinalOptionalChecksCompleted=sum(all(g['completed'] for g in r['finalOptionalChecks']) for r in losses))
    assert len(losses)==11 and len(exports)==6
    save(OUT/'inventory.json',dict(completedAt=datetime.now(timezone.utc).isoformat(),
        method='Census of all11candidate losses in the independently audited24game negative Mac native-exchange screen.',
        sourceInterpretation='King-risk counts are [used,dangerous]. Guard risk is conditional on retained sampled support, not a calibrated forecast or inevitability claim.',
        counts=counts,byColor=dict(colors),losses=losses,developmentExports=exports,
        sourceHashes=inputs,newGames=0,newTests=0,strengthEvidence=False,
        limitations=['Post-hoc observational inspection; no causal attribution to faster guards.',
            'Final no-zero-risk samples do not establish that every true-board continuation loses.',
            'This older Mac Idle Budget substrate predates combined-correctness repairs.',
            'Referee material values are audit-only and absent from private exports.',
            'No active study or candidate changed; exported contexts require separately registered revalidation.']))
    print(json.dumps(dict(output=str(OUT.relative_to(ROOT)),counts=counts,exports=len(exports))))


if __name__=='__main__':main()
