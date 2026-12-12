"""Post-decision audit of the draw trace and its opponent information partition."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def review(plan):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_information_cost.native_checks import engine
    prior=ROOT/plan['tracePlan'];trace_plan=read(prior);out=ROOT/trace_plan['output']
    assert read(out/'protocol.json')==trace_plan
    progress=read(out/'progress.json');gate=read(out/'gate.json')
    expected=['prepare']+[f'{mode}-{n}' for n in trace_plan['iterationCounts'] for mode in ['parent','passive','on']]
    assert progress['status']=='completed' and progress['active'] is None and gate['passed']
    assert [a['id'] for a in progress['attempts']]==expected
    assert all(a['status']=='completed' and a['returncode']==0 and a['error'] is None for a in progress['attempts'])
    for path,digest in trace_plan['hashes'].items():assert sha(ROOT/path)==digest,path
    for path,digest in gate['resultHashes'].items():assert sha(out/path)==digest,path
    row=read(out/'on-4096/decision.json')
    assert len(row['roots'])==1 and row['enumerationComplete'] and not row['truncated']
    assert row['certifiedRepetition']['exactCurrent'] and not row['certifiedRepetition']['supportLost']
    # This board is the private reconstruction's certified root, never a referee frame.
    board=FowBoard(row['roots'][0]);eng=engine(plan['seed'])
    root=eng.add_root_from_fen(row['roots'][0]);children=eng.expand_node(root,True)
    branches={chess.Move(f,t,p or None).uci():(cid,bkey) for f,t,p,cid,terminal,value,wkey,bkey in children}
    target=branches['d6d4'][0];iset=eng.node_infoset(target)
    equal=[]
    target_post=board.copy(stack=False);target_post.push_uci('d6d4')
    obs=observation(target_post,False)
    for action,(cid,bkey) in branches.items():
        if eng.node_infoset(cid)!=iset:continue
        post=board.copy(stack=False);post.push_uci(action)
        assert observation(post,False)==obs
        assert bkey==branches['d6d4'][1]
        assert {m.uci() for m in fow_moves(post)}=={m.uci() for m in fow_moves(target_post)}
        equal.append(action)
    result=[]
    for item in gate['results']:
        r=read(out/f"{item['mode']}-{item['iterations']}"/'result.json')
        fp=r['fingerprint'];t=r['valueTrace'];d=read(out/f"{item['mode']}-{item['iterations']}"/'decision.json')
        assert r['passed'] and fp['iterations']==item['iterations']
        assert d['error'] is None and d['decisionSeconds']<=d['budgetSeconds']+.1
        assert d['uci']['restarts']==d['uci']['hardKills']==0
        assert abs(t['historicalMean']-fp['values']['d6d4'])<1e-12
        mass=sum(fp['policy'].get(a,0) for a in equal if a!='d6d4')
        result.append(dict(mode=item['mode'],iterations=item['iterations'],move=fp['move'],
            historicalMean=t['historicalMean'],currentProfileValue=t['currentProfileValue'],
            targetPolicy=t['rootPolicy'],otherIndistinguishableActionMass=mass,
            peers={a:fp['policy'].get(a,0) for a in equal},
            drawReplyProbability=sum(z['probability'] for z in t['replies'] if z['terminal'] and z['leaf']==0)))
    assert len(equal)>1
    return dict(passed=True,traceAuditPassed=True,traceProtocolSha256=sha(prior),
        exactPrivateRoot=row['roots'][0],opponentObservation=obs,
        sharedOpponentInfoset=iset,indistinguishableActions=equal,measurements=result,
        interpretation='Counterfactual action values are against a shared opponent policy, not independent full-information best replies. An available draw on one hidden branch does not imply that branch must have current-policy value <=0. The prefill gate imposed an unjustified requirement; it remains failed and is not replaced by this audit.',
        noBotModification=True,newGames=0,strengthEvidence=False,defaultChanged=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--child',action='store_true');a=p.parse_args()
    plan=read(a.plan)
    if a.child:
        save(ROOT/plan['output']/'gate.json',review(plan));return
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
        job.run('partition-review',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--child'],60)


if __name__=='__main__':main()
