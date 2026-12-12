"""Count repeated exact subproblems at fixed work on sealed private fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha


def probe(case,native_path,out,mode):
    from benchmarks.misty_dfs_replay.native import load
    from benchmarks.misty_checkpoint_replay.recovery import extend_digest
    native=load(native_path);path=ROOT/case['fixture'];assert sha(path)==case['fixtureSha256']
    fixture=json.loads(path.read_text());assert not fixture['referenceTruthIncluded']
    first=next(t for t in fixture['turns'] if not t['mainWorlds']);last=[t for t in fixture['turns'] if not t['mainWorlds']][-1]
    origins=sorted((e for e in first['archiveEndpoints'] if e<first['endpoint']),reverse=True)
    start=time.monotonic();steps=0;records=[]
    for origin in origins:
        checkpoint=fixture['checkpoints'][str(origin)];digest=hashlib.sha256(b'uci-misty-v5').hexdigest()
        for event in fixture['events'][:origin]:digest=extend_digest(digest,event)
        assert digest==checkpoint['digest']
        cursor=native.DepthFirstReplay(checkpoint['fens'],fixture['case']['color']=='white',8192,case['seed'] ^ origin,False,mode,8192)
        for event in fixture['events'][origin:last['endpoint']]:
            # JSON arrays do not retain the tuple type required by PyO3.
            own,mv,vis,masks,cap,landing=event
            assert len(mv)==3
            cursor.append(own,tuple(mv),vis,masks,cap,landing)
            digest=extend_digest(digest,event)
        assert digest==last['digest']
        before=steps
        while steps<4000000 and not cursor.finished() and cursor.size()<32:
            assert time.monotonic()-start<60
            steps+=cursor.advance(.05,min(4096,4000000-steps),32)
        assert cursor.audit()
        lookups,hits,skips,evictions,entries=cursor.reuse_stats()
        records.append(dict(origin=origin,steps=steps-before,complete=cursor.finished(),worlds=cursor.size(),lookups=lookups,hits=hits,skips=skips,evictions=evictions,entries=entries))
        if cursor.size() or steps>=4000000:break
    lookups=sum(r['lookups'] for r in records);hits=sum(r['hits'] for r in records)
    result=dict(id=case['id'],mode=mode,origin=origin,endpoint=last['endpoint'],seed=case['seed'],steps=steps,seconds=time.monotonic()-start,origins=records,
        complete=cursor.finished(),worlds=cursor.size(),stats=list(cursor.stats()),lookups=lookups,hits=hits,duplicateFraction=hits/max(1,lookups),skips=skips,evictions=evictions,entries=entries,
        fixtureSha256=case['fixtureSha256'],strengthEvidence=False)
    save(out/'probe.json',result);print(json.dumps(result),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--case',type=Path);p.add_argument('--native');p.add_argument('--output',type=Path);p.add_argument('--mode',type=int);a=p.parse_args()
    if a.case:probe(json.loads(a.case.read_text()),a.native,a.output,a.mode);return
    with locked_job(a.plan) as job:
        assert json.loads((ROOT/job.plan['preflightGate']).read_text())['passed']
        manifest=json.loads((ROOT/job.plan['nativeManifest']).read_text());assert sha(manifest['path'])==manifest['sha256']
        rows=[]
        for case in job.plan['cases']:
            inputs=job.out/(case['id']+'-input.json');save(inputs,case)
            folder=job.run(case['id'],[job.runtime['pythonPath'],__file__,'--native',manifest['path'],'--case',inputs,'--mode','1','--output',job.out/case['id']],90)
            rows.append(json.loads((folder/'probe.json').read_text()))
        passed=sum(r['duplicateFraction']>=.10 for r in rows)>=2
        save(job.out/'gate.json',dict(passed=passed,cases=rows,selectionRule=job.plan['selectionRule'],strengthEvidence=False))


if __name__=='__main__':main()
