"""Qualify standby-first publication on consumed short-clock private histories."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.quick_standby import patch
from benchmarks.compiled_reach.quick_package import build
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha


def main(path):
    plan = read(path)
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan['remoteHashes']}
        for name, digest in pins.items(): assert sha(ROOT/name) == digest, name
        out = ROOT/plan['output']; out.mkdir()
        save(out/'protocol.json', plan)
        work = ROOT/plan['work']; work.mkdir()
        source = work/'source'
        shutil.copytree(ROOT/plan['baseSource'], source)
        assert {str(p.relative_to(source)):sha(p) for p in source.rglob('*.py')} == read(ROOT/plan['baseSourceManifest'])
        patch(source)
        save(work/'patched_sources.json', {str(p.relative_to(source)):sha(p) for p in source.rglob('*.py')})
        assert read(work/'patched_sources.json') == read(ROOT/plan['resumeManifest'])
        hw = hardware(plan['resources'], plan['resources']['maximumWorkers'])
        save(out/'hardware.json', hw)
        lanes = hw['lanes']
        os.sched_setaffinity(0, {c for lane in lanes for c in lane})
        try:
            # Same immutable-checkpoint tests, including default-off behavior.
            old_argv = sys.argv
            sys.argv = ['standby_contracts.py', plan['id']]
            try:
                module = runpy.run_path(str(ROOT/'benchmarks/compiled_reach/standby_contracts.py'))
                assert not module['b'].ENABLE_QUICK_STANDBY
                save(out/'contracts.json', module['test']())
            finally:
                sys.argv = old_argv
            def run(cmd, dest, lane):
                command = ['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',*map(str,cmd)]
                with dest.with_suffix('.log').open('x') as log:
                    subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
                return read(dest)
            def run_case(index, case, arms):
                with ThreadPoolExecutor(max_workers=4) as pool:
                    pending = []
                    for lane, arm in zip(lanes, arms):
                        dest = out/f'case-{index:02d}-{arm}.json'
                        pending.append(pool.submit(run,['benchmarks/compiled_reach/quick_probe.py',path,arm,ROOT/case,dest],dest,lane))
                    results = [p.result() for p in pending]
                return results
            rows = []
            for index, case in enumerate(plan['cases']):
                arms = ('old-fixed','old-growth','quick-fixed','quick-growth')
                if index < plan['resumedCases']:
                    results = []
                    for arm in arms:
                        old = ROOT/plan['resumeOutput']/f'case-{index:02d}-{arm}.json'
                        dest = out/old.name
                        shutil.copyfile(old, dest)
                        results.append(read(dest))
                else:
                    results = run_case(index, case, arms)

                for arm, result in zip(arms, results):
                    row = result['turn']; kept = result['checkpoint']
                    required = row['source'] not in ('book','emergency')
                    good = not required or bool((row['kingGuard'] or {}).get('completed') and kept['fullyCheckedMove']==row['move'])
                    assert row['uci']['restarts']==row['uci']['hardKills']==0
                    assert row['decisionSeconds'] <= row['budgetSeconds']+.05
                    assert row['error'] is None or row['source']=='search_checkpoint'
                    if arm.startswith('quick'): assert good, (index, arm, row)
                    rows.append(dict(case=index,arm=arm,required=required,checked=good,move=row['move'],
                                     seconds=row['decisionSeconds'],iterations=row['iterations'],nodes=row['treeNodes']))
                save(out/f'decisions-through-{index:02d}.json',rows)
                print('private case',index,'passed',flush=True)
            save(out/'decisions.json', rows)
            assert sum(not r['checked'] for r in rows if r['arm'].startswith('old')) >= 1
            assert all(sum(r['required'] for r in rows if r['arm']==arm)>=8 for arm in ('quick-fixed','quick-growth'))
            for mode in ('guard','expansion','hard','late_commit'):
                dest=out/(mode+'.json')
                result=run(['benchmarks/compiled_reach/quick_fault_probe.py',path,mode,dest],dest,lanes[0])
                assert result['passed']
                print('fault',mode,'passed',flush=True)
            receipts={}
            for arm in ('fixed','growth'):
                receipt=build(ROOT/plan['parentArchive'],source,out,arm)
                receipt['wire']=wire(ROOT/plan['python'],out/arm/'package',out/(arm+'-wire.jsonl'),plan['wireSeed'])
                row,=map(json.loads,(out/(arm+'-wire.jsonl')).read_text().splitlines())
                assert row['anytimeSearch']['quickStandby'] and row['anytimeSearch']['checkedMove']==row['move']
                receipts[arm]=receipt
            for name,digest in pins.items(): assert sha(ROOT/name)==digest,name
            save(out/'packages.json',receipts)
            save(out/'review.json',dict(passed=True,cases=len(plan['cases']),decisions=len(rows),resumedCases=plan['resumedCases'],
                oldIncomplete=sum(not r['checked'] for r in rows if r['arm'].startswith('old')),
                quickIncomplete=0,packages=receipts,strengthEvidence=False))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)))
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path)
    main(p.parse_args().plan.resolve())
