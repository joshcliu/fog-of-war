"""One frozen, parallel private-context diagnostic; no automatic strength games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,value):
    with Path(p).open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    import benchmarks.sketch5_parallel as parallel
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes'])
        for source in (plan['remoteHashes'],read(ROOT/plan['buildManifest'])['hashes']):
            for path,h in source.items():
                assert path not in pins or pins[path]==h;pins[path]=h
        python=ROOT/plan['python'];pins[str(python.resolve().relative_to(ROOT))]=sha(python.resolve())
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());save(out/'frozen-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan)))
        hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        (out/'startup.lock').touch(exist_ok=False)
        folder=ROOT/plan['build']/'candidate'
        paths=os.pathsep.join(map(str,[folder/'native',folder/'source/src',ROOT,ROOT/'vendor/mit-starter']))
        def run(label,index=None,lane=0):
            cmd=['env','PYTHONPATH='+paths,'PYTHONDONTWRITEBYTECODE=1',python,
                 ROOT/'benchmarks/continual_search/discovery_probe.py','--plan',a.plan.resolve(),'--output',out/label]
            cmd+=['--contracts'] if index is None else ['--index',str(index)]
            ex=parallel.run_logged(cmd,out/label,lane,timeout=plan['childSeconds'],slot_fd=fd)
            assert ex['returncode']==0,label+' failed'
            assert ex['peakProcessTreeRssBytes']<plan['resources']['rssGateGiB']*1024**3
            result=read(out/label/'result.json');assert result['passed'];return result
        failed=True;attempts=[]
        try:
            checks=run('contracts');assert checks['retainedStructure']
            def work(index,lane):
                run(f'case-{index}',index,lane);return dict(index=index,lane=lane,ok=True)
            def publish(row):
                attempts.append(row);parallel.save(out/'progress.json',dict(status='running',attempts=attempts))
            rows=schedule(list(range(len(plan['cases']))),hw['lanes'],work,publish)
            assert len(rows)==len(plan['cases']) and all(r['ok'] for r in rows),'Diagnostic stopped; no reruns'
            cases=[read(out/f'case-{i}/result.json') for i in range(len(plan['cases']))]
            newly_supported=0;changes=0;improvements=0;regressions=0;control_harm=0;comparisons=[]
            for c in cases:
                arms={r['arm']:r for r in c['arms']};d=arms['directed'];u=arms['random'];b=arms['unchanged']
                assert d['added']==u['added'] and d['rootsAfter']==u['rootsAfter']
                newly_supported+=d['initialRootDanger']==0 and d['addedInitialDanger']>0
                changes+=d['move']!=u['move']
                improvements+=d['finalBeliefDanger']<u['finalBeliefDanger']
                regressions+=d['finalBeliefDanger']>u['finalBeliefDanger']
                control_harm+=u['finalBeliefDanger']==0 and d['finalBeliefDanger']>0
                comparisons.append(dict(case=c['id'],worlds=d['worlds'],initial=d['initialBeliefDanger'],
                    unchanged=b['finalBeliefDanger'],random=u['finalBeliefDanger'],directed=d['finalBeliefDanger'],
                    addedWitnesses=d['addedInitialDanger'],initialSampleDanger=d['initialRootDanger']))
            total_delta=sum((r['random']-r['directed'])/r['worlds'] for r in comparisons)
            applicable=newly_supported>=1 and changes>=1 and improvements>=1 and total_delta>0 and control_harm==0
            save(out/'gate.json',dict(completed=True,passed=applicable,integrityPassed=True,
                cases=len(cases),newlySupportedCases=newly_supported,changedActions=changes,
                improvedCases=improvements,regressedCases=regressions,newDangerFromSafeRandom=control_harm,
                summedCompatibleFractionReduction=total_delta,comparisons=comparisons,
                strengthEvidence=False,automaticGames=False,defaultChanged=False,
                interpretation='Historical fixed-iteration mechanism test, deliberately biased support enrichment; no probability or strength claim.'))
            passed=applicable
            parallel.save(out/'progress.json',dict(status='completed',attempts=rows,passed=passed));failed=False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));parallel.save(out/'progress.json',dict(status='failed',attempts=attempts));raise
        finally:
            save(out/'inputs-after.json',verify())
            save(out/'terminal.json',dict(failed=failed,checkedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':main()
