"""Predeclared development audit; no strength games follow automatically."""
import argparse
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.anytime_growth import patch
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main(path):
    plan=read(path)
    with compute_slot(plan['id']):
        for name,digest in plan['hashes'].items():
            assert sha(ROOT/name)==digest,name
        out,work=ROOT/plan['output'],ROOT/plan['work']
        out.mkdir(); work.mkdir()
        save(out/'protocol.json',plan)
        try:
            shutil.copytree(ROOT/plan['parentWork']/'refinement',work/'source')
            patch(work/'source')
            save(work/'patched_sources.json',{str(p.relative_to(work/'source')):sha(p)
                for p in (work/'source/src').rglob('*.py')})
            shutil.copy(work/'patched_sources.json',out/'patched_sources.json')
            with (out/'expansion-contracts.log').open('x') as log:
                subprocess.run([sys.executable,'-B','benchmarks/compiled_reach/growth_contracts.py',path],
                               stdout=log,stderr=subprocess.STDOUT,check=True,timeout=90)
            rows=[]
            for i,case in enumerate(plan['cases']):
                result={}
                arms=plan['arms'][i%len(plan['arms']):]+plan['arms'][:i%len(plan['arms'])]
                for arm in arms:
                    dest=out/f'{i:02}-{arm}.json'
                    with dest.with_suffix('.log').open('x') as log:
                        subprocess.run([sys.executable,'-B','benchmarks/compiled_reach/growth_probe.py',
                                        path,arm,ROOT/case,dest],stdout=log,stderr=subprocess.STDOUT,
                                       check=True,timeout=180)
                    result[arm]=read(dest)
                    x=result[arm]; r=x['turn']; kept=x['checkpoint']
                    assert r['error'] is None and r['source'] in ('search','search_checkpoint','book'),(i,arm,r['error'])
                    assert r['decisionSeconds']<=r['budgetSeconds'],(i,arm,'clock')
                    assert r['uci']['restarts']==r['uci']['hardKills']==0
                    assert r['treeNodes']<=x['growth']['capacity']
                    assert x['growth']['atomicMaxSeconds']<=plan['atomicMaxSeconds']
                    if arm!='off':
                        assert kept['fullyCheckedMove']==r['move'] and kept['fullyCheckedIterations']>=1
                        assert not r['guardIncomplete'] or kept['usedCheckedCheckpoint']
                    if arm=='off':
                        parent=read(ROOT/plan['parentEvidence']/f'{i:02}-parent.json')
                        for k in ('move','iterations','treeNodes','roots'):
                            assert r[k]==parent['turn'][k],(i,'disabled parity',k)
                        assert {k:v for k,v in r['kingGuard'].items() if k!='seconds'} == {k:v for k,v in parent['turn']['kingGuard'].items() if k!='seconds'}, (i,'disabled guard semantics')
                for arm,x in result.items():
                    for k in ('caseSha256','legal','events','digest','nativeSha256'):
                        assert x[k]==result['fixed'][k],(i,arm,k)
                    for k in ('roots','currentWorlds','endpoint'):
                        assert x['turn'][k]==result['fixed']['turn'][k],(i,arm,k)
                rows.append(result)
                print('case',i,{a:(x['turn']['iterations'],x['turn']['treeNodes'],x['turn']['move'])
                                for a,x in result.items()},flush=True)
            wider=sum(r['growth']['turn']['treeNodes']>r['fixed']['turn']['treeNodes'] for r in rows)
            report=dict(cases=len(rows),contractsPassed=True,defaultOffPassed=True,moreTreeCases=wider,
                movesChanged=sum(r['growth']['turn']['move']!=r['fixed']['turn']['move'] for r in rows),
                passed=wider>=plan['minimumMoreTreeCases'],arms={a:dict(
                    medianIterations=statistics.median(r[a]['turn']['iterations'] for r in rows),
                    medianNodes=statistics.median(r[a]['turn']['treeNodes'] for r in rows),
                    medianSeconds=statistics.median(r[a]['turn']['decisionSeconds'] for r in rows),
                    savedDecisionUses=sum(r[a]['checkpoint']['usedCheckedCheckpoint'] for r in rows),
                    incompleteLaterChecks=sum(bool(r[a]['turn']['guardIncomplete']) for r in rows),
                    maxAtomicSeconds=max(r[a]['growth']['atomicMaxSeconds'] for r in rows)) for a in plan['arms']})
            save(out/'review.json',report)
            print(report,flush=True)
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)))
            raise
        finally:
            for name,digest in plan['hashes'].items():
                assert sha(ROOT/name)==digest,name


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
