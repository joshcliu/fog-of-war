"""Fresh frozen-neural-policy diagnostic with a private tactical certificate mask."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)


def main():
    from benchmarks.compute_slot import compute_slot
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);a=parser.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    with compute_slot(plan['id']):
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        start=time.monotonic();progress=dict(status='preflight',evaluations=[],modelUpdates=0)
        def verify():
            assert time.monotonic()-start<plan['wallSeconds'],'Study wall guard'
            assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss<plan['maximumMacRssBytes'],'RSS guard'
            for p,h in plan['hashes'].items():assert sha(ROOT/p)==h,p
        def record(status):
            progress.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
        try:
            assert sys.platform=='darwin';verify()
            freeze=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
            assert hashlib.sha256(freeze.encode()).hexdigest()==plan['runtime']['freezeSha256']
            (out/'environment.txt').write_text(freeze)
            contracts=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_selfplay_certified_policy.py','-v'],capture_output=True,text=True)
            (out/'contracts.log').write_text(contracts.stdout+contracts.stderr);save(out/'contracts.json',dict(returncode=contracts.returncode));assert contracts.returncode==0
            import numpy as np
            import torch
            from research.selfplay.bot import load
            from research.selfplay.certified_policy import CertifiedPolicy
            from research.selfplay.evaluation import evaluate_rules
            from research.selfplay.league import allocate,collect_opponents
            from research.selfplay.episodes import state_digest,BatchAborted
            from benchmarks.selfplay_foundation.audit_league import audit_collection,audit_rules
            torch.set_num_threads(1);torch.set_float32_matmul_precision('highest')
            base=load(ROOT/plan['parent']['path']);warm=load(ROOT/plan['warm']['path'])
            assert state_digest(base)==plan['parent']['stateDigest'] and state_digest(warm)==plan['warm']['stateDigest']
            models={'control':CertifiedPolicy.from_base(base,False),'certified':CertifiedPolicy.from_base(base,True),'warm':warm}
            digests={k:state_digest(v) for k,v in models.items()};save(out/'model-identities.json',digests)
            comparisons={};rules={};directory=out/'evaluation';directory.mkdir()
            for spec in plan['evaluation']['neural']:
                points=[]
                for block,offset in enumerate(range(0,len(spec['seeds']),64)):
                    verify();name=spec['id']+f'-block-{block}';record(name);folder=directory/name;folder.mkdir()
                    seeds=spec['seeds'][offset:offset+64]
                    allocation=allocate(seeds,len(seeds)//2,['opponent'],np.random.default_rng(spec['allocationSeed']+block))
                    request=[dict(seed=s.seed,learnerWhite=s.learner_white,opponent=s.opponent) for s in allocation]
                    save(folder/'request.json',request)
                    try:episodes,data=collect_opponents(models[spec['candidate']],allocation,{'opponent':models[spec['opponent']]},'cpu',plan['maxEpisodePlies'],plan['batchWallSeconds'])
                    except BatchAborted as error:save(folder/'failed.json',error.audit);raise
                    save(folder/'collection.json',data)
                    save(folder/'audit.json',audit_collection(data,request,digests[spec['candidate']],{'opponent':digests[spec['opponent']]}))
                    points.extend(g['learnerPoints'] for g in data['games']);del episodes
                paired=np.asarray([(points[i]+points[i+1])/2 for i in range(0,len(points),2)])
                rng=np.random.default_rng(spec['bootstrapSeed']);interval=np.quantile(paired[rng.integers(len(paired),size=(10000,len(paired)))].mean(1),[.025,.975]).tolist()
                summary=dict(id=spec['id'],points=sum(points),games=len(points),pointRate=float(paired.mean()),pairedPoints=paired.tolist(),paired95Interval=interval,diagnosticOnly=True)
                save(directory/(spec['id']+'-summary.json'),summary);comparisons[spec['id']]=summary;progress['evaluations'].append(summary)
            for arm in ('control','certified'):
                rules[arm]={}
                for spec in plan['evaluation']['rules']:
                    verify();name=arm+'-'+spec['style'];record(name)
                    try:data=evaluate_rules(models[arm],spec['seeds'],spec['style'],'cpu',plan['maxEpisodePlies'],plan['batchWallSeconds'])
                    except BatchAborted as error:save(directory/(name+'-failed.json'),error.audit);raise
                    save(directory/(name+'.json'),data);save(directory/(name+'-audit.json'),audit_rules(data))
                    summary={k:data[k] for k in ('points','gameCount','pairedPoints')};rules[arm][spec['style']]=summary;progress['evaluations'].append(dict(id=name,**summary))
            total=sum(x['games'] for x in comparisons.values())+sum(x['gameCount'] for a in rules.values() for x in a.values())
            assert total==plan['evaluation']['expectedGames'] and digests=={k:state_digest(v) for k,v in models.items()};verify()
            delta={s:(rules['certified'][s]['points']-rules['control'][s]['points'])/rules['control'][s]['gameCount'] for s in rules['control']}
            limits=plan['evaluation']['gate'];signal=(comparisons['certified-v-control']['pointRate']>=limits['minHeadToHead'] and comparisons['certified-v-warm']['pointRate']>=limits['minWarm'] and all(v>=-limits['maxRuleRegression'] for v in delta.values()))
            save(out/'gate.json',dict(passed=True,executionComplete=True,diagnosticSignalPassed=signal,planSha256=sha(a.plan),evaluationGames=total,comparisons=comparisons,rules=rules,rulePointRateDifference=delta,modelUpdates=0,modelIdentities=digests,elapsedSeconds=time.monotonic()-start,peakRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,clockedStrengthEvidence=False,defaultChanged=False,selectedForSubmission=False,independentTerminalReplayPending=True))
            record('completed; independent review required; no default promotion')
        except BaseException as error:
            progress['error']=repr(error);record('failed; preserve every attempt')
            save(out/'gate.json',dict(passed=False,error=repr(error),modelUpdates=0));raise


if __name__=='__main__':main()
