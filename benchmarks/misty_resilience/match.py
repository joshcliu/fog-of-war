"""One repair-arm game with the existing referee and additional decision audit."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from benchmarks.misty_v1_opponents.match import audit_protocol,command_for
from benchmarks.misty_idle_budget.match import audit_idle


def audit_repairs(row, history, flags):
    """Audit cached decisions using private input; never evaluate referee truth."""
    import chess
    emergency='--private-emergency' in flags
    evidence='--evidence-guard' in flags
    assert '--shadow-belief' not in flags
    assert row['selectedBelief']=='main' and row['shadowBelief'] is None
    main=row['mainBelief']
    assert main['worlds']==row['currentWorlds'] and main['snapshot']==row['snapshot']
    assert main['complete']==row['enumerationComplete'] and main['truncated']==row['truncated']
    legal={m.uci() for m in history.legal_moves()}
    assert row['move'] in legal
    report=row['privateEmergency']
    if not emergency:
        assert report is None
    else:
        assert report['legal']==len(legal)
        scores=report['scores'];keys=[r['move'] for r in scores]
        assert len(keys)==len(set(keys))==report['evaluated'] and set(keys)<=legal
        assert report['evaluated']<=report['legal']
        if report['reason']=='visible royal capture':
            assert not scores
            if row['source']=='emergency':
                target=chess.Move.from_uci(row['move']).to_square
                assert history.current[target]==('k' if history.side else 'K')
        else:
            assert report['reason']=='private native-derived policy'
            assert report['completed']==(len(scores)==len(legal))
            for score in scores:
                assert math.isfinite(score['score'])
                assert len(score['rank'])==3 and score['rank'][2]==score['score']
            if row['source']=='emergency' and scores:
                best=max(tuple(r['rank']) for r in scores)
                chosen=min(r['move'] for r in scores if tuple(r['rank'])==best)
                assert chosen==row['move'],'Emergency did not retain best completed score'
            elif row['source']=='emergency':
                assert row['move']==min(legal),'Expired emergency has wrong legal placeholder'
    changes=row['evidenceGuard']
    if not evidence:
        assert changes is None
        return dict(emergencyUsed=int(emergency and row['source']=='emergency'),guardRejections=0)
    assert isinstance(changes,list)
    table=row['kingGuard']
    rejects=0
    for change in changes:
        if change.get('proposal') and change['output']!=change['proposal']:rejects+=1
        if change['input']==change['output']:continue
        assert change['output'] in legal
        if change['reason']=='visible royal capture':
            target=chess.Move.from_uci(change['output']).to_square
            assert history.current[target]==('k' if history.side else 'K')
            continue
        assert table and table['completed']
        assert table['endpoint']==row['endpoint'] and table['digest']==row['digest']
        n=table['worlds'];assert n>0
        before,after=table['counts'][change['input']],table['counts'][change['output']]
        assert before[0]==after[0]==n
        bv,av=(table['values'][change[k]] for k in ('input','output'))
        assert not(after[1]>before[1] and av<=bv),'Dominated guard accepted'
        if av>bv and after[1]<=before[1]:continue
        # Recompute the mathematical evidence condition independently of the
        # candidate's selection routine. No sampled safety-as-certainty claim.
        def bounds(k):
            z=2.576;p=k/n;den=1+z*z/n
            center=(p+z*z/(2*n))/den
            radius=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
            return center-radius,center+radius
        assert bounds(before[1])[0]>=.10 and bounds(after[1])[1]<bounds(before[1])[0]
        assert max(table['values'].values())-av<=.20
    return dict(emergencyUsed=int(emergency and row['source']=='emergency'),guardRejections=rejects)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',required=True);p.add_argument('--stage',required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--color',choices=('black','white'),required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert a.arm in plan['arms'] and a.stage in plan['stageOrder']
    spec=plan[a.stage];manifest=json.loads((ROOT/plan['manifest']).read_text())
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    stem=f'{a.seed}-{a.color}'
    paths=[out/(stem+s) for s in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    ids=[a.arm,'parent'];sides=[a.color,'white' if a.color=='black' else 'black']
    commands=[command_for(n,plan,manifest,a.seed+i*1000000,paths[i]) for i,n in enumerate(ids)]
    labels=[plan['bots'][n]['label'] for n in ids]
    ordered=commands if a.color=='white' else commands[::-1]
    names=labels if a.color=='white' else labels[::-1]
    (out/'commands.json').write_text(json.dumps(ordered,indent=2)+'\n')
    start=time.monotonic()
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'],
                     white_name=names[0],black_name=names[1])
    (out/(stem+'.json')).write_text(json.dumps(replay,indent=2)+'\n')
    rows=[[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result=replay['result']
    score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if a.color=='white' else '0-1'))
    game=dict(arm=a.arm,seed=a.seed,color=a.color,opponent='parent',pairing='parent',candidate=a.arm,
        score=score,result=result,reason=replay['reason'],failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1,seconds=time.monotonic()-start,metrics=rows[0],replay=stem+'.json')
    (out/'summary.json').write_text(json.dumps(dict(games=[game]),indent=2)+'\n')
    audit=dict(protocolErrors=[],clockAnomalies=[],candidateForfeits=0,opponentForfeits=0,
        idleBudgetActivations=0,idleBudgetRecoveries=0,privateEmergencyUses=0,guardRejections=0)
    try:
        audit.update(audit_pair(out,spec['increment'],1))
        audit['initialization']=audit_protocol(replay,dict(zip(sides,rows)),
            {side:'bounded-misty' for side in sides},spec)
        from benchmarks.misty_bridge.adapter import PrivateHistory
        history=PrivateHistory(a.color=='white');seen=-1
        for row in rows[0]:
            while seen<row['ply']:
                seen+=1;history.accept(replay['frames'][seen][a.color])
            extra=audit_repairs(row,history,plan['bots'][a.arm]['flags'])
            audit['privateEmergencyUses']+=extra['emergencyUsed'];audit['guardRejections']+=extra['guardRejections']
            activated,recovered=audit_idle(row)
            audit['idleBudgetActivations']+=activated;audit['idleBudgetRecoveries']+=recovered
        for row in rows[1]:audit_idle(row)
    except (AssertionError,ValueError,KeyError,TypeError) as error:
        audit['protocolErrors'].append(repr(error))
    audit['candidateEmergencyDecisions']=sum(r['source']=='emergency' for r in rows[0])
    audit['opponentEmergencyDecisions']=sum(r['source']=='emergency' for r in rows[1])
    audit['passed']=not(game['failure'] or result=='*' or audit['clockAnomalies'] or audit['protocolErrors'])
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}),flush=True)
    if not audit['passed']:raise SystemExit('Preserved failed attempt; stop for review')


if __name__=='__main__':main()
