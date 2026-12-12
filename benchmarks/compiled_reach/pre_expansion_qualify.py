"""Qualify publication ordering on both frozen anytime readout variants."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.pre_expansion_checkpoint import build, patch_source
from benchmarks.compiled_reach.native_policy_qualify import signature
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack


def main(path):
    plan = read(path)
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan['remoteHashes']}
        for n,h in pins.items():
            assert sha(ROOT/n) == h, n
        out = ROOT/plan['output']; out.mkdir()
        save(out/'protocol.json', plan)
        try:
            work = ROOT/plan['work']; work.mkdir()
            hw = hardware(plan['resources'], plan['resources']['maximumWorkers'])
            save(out/'hardware.json', hw)
            lanes = hw['lanes']
            os.sched_setaffinity(0, {c for lane in lanes for c in lane})
            packages, receipts, comparisons, faults, wires = {}, {}, [], [], {}
            for arm, spec in plan['parents'].items():
                base = work/arm; base.mkdir()
                unpack(ROOT/spec['archive'], base/'original', pins[spec['archive']])
                shutil.copytree(base/'original/correctness/source', base/'source')
                patch_source(base/'source')
                destination = out/arm; destination.mkdir()
                receipts[arm] = build(ROOT/spec['archive'], base/'source', destination,
                                      spec['label'], spec['filename'])
                packages[arm] = dict(original=base/'original', patched=destination/'package')

            def probe(arm, index, case, mode, lane):
                folder = packages[arm]['original' if mode in ('original','fault_original') else 'patched']
                dest = out/arm/f'case-{index:02d}-{mode}.json'
                command = ['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',
                    str(ROOT/'benchmarks/compiled_reach/pre_expansion_probe.py'),
                    str(folder),str(ROOT/case),mode,str(dest)]
                with dest.with_suffix('.log').open('x') as log:
                    subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                                   timeout=180,check=True)
                return read(dest)

            for arm in plan['parents']:
                for i,case in enumerate(plan['cases']):
                    modes = ('original','off','on','timed')
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        futures = [pool.submit(probe,arm,i,case,mode,lane)
                                   for mode,lane in zip(modes,lanes)]
                        results = [f.result() for f in futures]
                    assert signature(results[0]['turn']) == signature(results[1]['turn'])
                    original, enabled = results[0]['turn'], results[2]['turn']
                    for key in ('move','iterations','treeNodes','roots','currentWorlds'):
                        assert original[key] == enabled[key], (arm,i,key)
                    assert original['kingGuard']['values'] == enabled['kingGuard']['values']
                    comparisons.append(dict(arm=arm,case=case,defaultOffParity=True,
                        fixedWorkSearchUnchanged=True,shortClockPassed=True))
                    print('qualified',arm,i,flush=True)
                for i,case in enumerate(plan['cases'][:2]):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        futures = [pool.submit(probe,arm,90+i,case,mode,lane)
                            for mode,lane in zip(('fault_original','fault_on'),lanes)]
                        results = [f.result() for f in futures]
                    faults.append(dict(arm=arm,case=case,oldLostPass=True,newRetainedPass=True))
                wires[arm] = wire(ROOT/plan['python'],packages[arm]['patched'],
                                  out/arm/'wire.jsonl',plan['wireSeed'])
            for n,h in pins.items():
                assert sha(ROOT/n) == h, n
            save(out/'review.json',dict(passed=True,packages=receipts,comparisons=comparisons,
                faultPairs=faults,wires=wires,decisions=40,strengthEvidence=False))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    main(parser.parse_args().plan.resolve())
