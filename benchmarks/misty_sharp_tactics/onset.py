"""Describe private danger/material trajectories in the closed Linux cohort.

No model fitting, new move choices, search, or strength evaluation. Referee truth
is joined only after the private trajectory and its landmarks have been saved.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged,save,sha

VALUES={'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}


def read(path):
    return json.loads(Path(path).read_text())


def material(text,side):
    return sum(VALUES[c.lower()]*(1 if c.isupper()==side else -1)
               for c in text if c.lower() in VALUES)


def private_row(row,view,side,inherited):
    guard=row.get('kingGuard') or {}
    counts=guard.get('counts',{}) if guard.get('completed') else {}
    # Zero-supported actions are unavailable, not safe. Flag partial support.
    risk={m:d/n for m,(n,d) in counts.items() if n>0}
    all_supported=bool(counts) and all(n==guard['worlds'] and n>0 for n,d in counts.values())
    margins=[]
    for fen in row['roots']:
        b=FowBoard(fen)
        assert b.turn==side and observation(b,side)==view
        margins.append(material(fen.split()[0],side))
    values=guard.get('values',{})
    return dict(ply=row['ply'],move=row['move'],source=row['source'],
        worlds=row['currentWorlds'],complete=row['enumerationComplete'],
        inheritedPruning=inherited,privateOwnMaterial=sum(VALUES[c.lower()] for c in view if c.lower() in VALUES and c.isupper()==side),
        visibleEnemyMaterial=sum(VALUES[c.lower()] for c in view if c.lower() in VALUES and c.isupper()!=side),
        chosenRisk=risk.get(row['move']),minRisk=min(risk.values()) if risk else None,
        allActionsSupported=all_supported,allActionsPositive=all_supported and min(risk.values())>0,
        chosenSearchValue=values.get(row['move']),maxSearchValue=max(values.values()) if values else None,
        sampledMaterialMean=statistics.mean(margins) if margins else None,
        sampledMaterialMin=min(margins) if margins else None,
        sampledMaterialMax=max(margins) if margins else None,roots=len(margins))


def landmarks(rows):
    first=next((i for i,r in enumerate(rows) if r['allActionsPositive']),None)
    last_run=None
    if rows and rows[-1]['allActionsPositive']:
        last_run=len(rows)-1
        while last_run>0 and rows[last_run-1]['allActionsPositive']:
            last_run-=1
    indexes=dict(firstAllPositive=first,finalPositiveRunStart=last_run,
                 beforeFinalPositiveRun=last_run-1 if last_run is not None and last_run>0 else None,
                 final=len(rows)-1 if rows else None)
    return {k:rows[i] if i is not None else None for k,i in indexes.items()}


def contracts():
    assert material('KQrrpp',True)==-3 and material('KQrrpp',False)==3
    r=[dict(ply=i,allActionsPositive=x) for i,x in enumerate([False,True,False,True,True])]
    m=landmarks(r)
    assert m['firstAllPositive']['ply']==1 and m['finalPositiveRunStart']['ply']==3
    assert m['beforeFinalPositiveRun']['ply']==2
    assert landmarks(r[:-1]+[dict(ply=4,allActionsPositive=False)])['finalPositiveRunStart'] is None
    assert landmarks([])['final'] is None
    return dict(passed=True,controls=5)


def analyze(plan,out):
    save(out/'contracts.json',contracts())
    base=ROOT/plan['sourceOutput'];closed=read(base/'screen-summary.json')
    private=[];actual=[];game_meta=[]
    for opponent in plan['opponents']:
        assert len(closed['games'][opponent])==24
        for game in closed['games'][opponent]:
            p=base/game['replay'];replay=read(p)
            metrics=[json.loads(l) for l in p.with_name(p.stem+'-metrics.jsonl').read_text().splitlines()]
            gid=f"{opponent}-{game['seed']}-{game['color']}";side=game['color']=='white'
            trajectory=[];pruned=False
            for row in metrics:
                frame=replay['frames'][row['ply']]
                assert replay['frames'][row['ply']+1]['move']==row['move']
                pruned |= row['truncated'] or row['droppedContinuations']>0
                trajectory.append(private_row(row,frame[game['color']],side,pruned))
            private.append(dict(game=gid,trajectory=trajectory,landmarks=landmarks(trajectory)))
            # Hold truth separately, never supply it to private_row/landmarks.
            actual.append(dict(game=gid,rows=[dict(ply=r['ply'],material=material(replay['frames'][r['ply']]['board'],side)) for r in metrics]))
            game_meta.append(dict(game=gid,opponent=opponent,score=game['score']))
    assert len(private)==120
    save(out/'private-trajectories.json',private)
    save(out/'private-landmarks.json',[dict(game=g['game'],landmarks=g['landmarks']) for g in private])
    private_hash=sha(out/'private-trajectories.json')
    save(out/'actual-material.json',actual)
    summaries=[]
    for p,a,meta in zip(private,actual,game_meta,strict=True):
        assert p['game']==a['game']==meta['game']
        truth={r['ply']:r['material'] for r in a['rows']}
        land={name:dict(**r,actualMaterial=truth[r['ply']]) if r else None for name,r in p['landmarks'].items()}
        summaries.append(dict(**meta,landmarks=land,
            allPositiveTurns=sum(r['allActionsPositive'] for r in p['trajectory']),
            totalTurns=len(p['trajectory']),emergencies=sum(r['source']=='emergency' for r in p['trajectory'])))
    save(out/'game-summaries.json',summaries)
    groups={}
    for label,score in [('loss',0),('draw',.5),('win',1)]:
        selected=[g for g in summaries if g['score']==score]
        onset=[g['landmarks']['finalPositiveRunStart'] for g in selected if g['landmarks']['finalPositiveRunStart']]
        final=[g['landmarks']['final'] for g in selected]
        groups[label]=dict(games=len(selected),everAllPositive=sum(g['allPositiveTurns']>0 for g in selected),
            endsAllPositive=len(onset),finalActualAhead=sum(r['actualMaterial']>0 for r in final),
            finalActualEqual=sum(r['actualMaterial']==0 for r in final),
            finalActualBehind=sum(r['actualMaterial']<0 for r in final),
            onsetActualAhead=sum(r['actualMaterial']>0 for r in onset),
            onsetActualBehind=sum(r['actualMaterial']<0 for r in onset),
            onsetActualEqual=sum(r['actualMaterial']==0 for r in onset),
            onsetSampledMean=statistics.mean(r['sampledMaterialMean'] for r in onset if r['sampledMaterialMean'] is not None) if onset else None,
            onsetActualMean=statistics.mean(r['actualMaterial'] for r in onset) if onset else None)
    save(out/'audit.json',dict(passed=True,games=120,privateTrajectorySha256=private_hash,
        decisions=sum(g['totalTurns'] for g in summaries),groups=groups,newGames=0,
        strengthEvidence=False,defaultChanged=False,
        limitation='Descriptive outcome-grouped trajectories, not calibration, causal attribution or counterfactual saved games. Piece values are an accounting convention; material advantage does not imply a winning Fog of War position.'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--child-output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.child_output:analyze(plan,a.child_output);return
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed']
            save(out/'progress.json',dict(status='running',checkedAt=datetime.now(timezone.utc).isoformat()))
            result=run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),'--child-output',out/'analysis'],
                out/'analysis',0,timeout=plan['wallSeconds'],slot_fd=fd)
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
            verify();save(out/'audit.json',read(out/'analysis/audit.json'))
            save(out/'progress.json',dict(status='completed',checkedAt=datetime.now(timezone.utc).isoformat(),newGames=0))
        except BaseException as exc:
            save(out/'failure.json',dict(passed=False,error=repr(exc)));raise


if __name__=='__main__':main()
