"""Package and qualify direct search readout before any strength games."""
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
from benchmarks.compiled_reach.native_policy import build, patch_source
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.persistent_opponent.package_repair import wire
from benchmarks.submission_composition.study import read, save, sha, unpack


def signature(row):
    guard = row['kingGuard']
    return dict(**{k:row[k] for k in ('move','source','iterations','treeNodes','roots','currentWorlds','commits')},
        king={k:guard[k] for k in ('completed','counts','values','input','output')},
        guards=[{k:g[k] for k in ('name','completed','input','output')} for g in row['guards']])


def main(path):
    plan = read(path)
    with compute_slot(plan['id']):
        pins = {**plan['hashes'], **plan['remoteHashes']}
        for n,h in pins.items(): assert sha(ROOT/n) == h, n
        out = ROOT/plan['output']; out.mkdir()
        save(out/'protocol.json', plan)
        try:
            work = ROOT/plan['work']; work.mkdir()
            parent = work/'parent'
            unpack(ROOT/plan['parentArchive'], parent, pins[plan['parentArchive']])
            source = work/'source'
            shutil.copytree(parent/'correctness/source', source)
            patch_source(source)
            save(out/'patched_sources.json', {str(p.relative_to(source)):sha(p) for p in source.rglob('*.py')})
            receipt = build(ROOT/plan['parentArchive'], source, out)
            hw = hardware(plan['resources'], plan['resources']['maximumWorkers'])
            save(out/'hardware.json', hw)
            lanes = hw['lanes']
            os.sched_setaffinity(0, {c for lane in lanes for c in lane})
            previous = sys.argv
            sys.argv = ['standby_contracts.py', plan['id']]
            try:
                module = runpy.run_path(str(ROOT/'benchmarks/compiled_reach/standby_contracts.py'))
                assert not module['b'].ENABLE_NATIVE_POLICY_COMMIT
                save(out/'contracts.json', module['test']())
            finally:
                sys.argv = previous
            def probe(index, case, mode, lane):
                folder = parent if mode == 'parent' else out/'candidate-package'
                dest = out/f'case-{index:02d}-{mode}.json'
                cmd = ['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',
                    str(ROOT/'benchmarks/compiled_reach/native_policy_probe.py'),str(folder),
                    str(ROOT/case),mode,str(plan['increment']),str(dest)]
                with dest.with_suffix('.log').open('x') as log:
                    subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
                return read(dest)
            comparisons = []
            for i, case in enumerate(plan['cases']):
                modes = ('parent','off','on','timed')
                with ThreadPoolExecutor(max_workers=4) as pool:
                    futures = [pool.submit(probe,i,case,mode,lane) for mode,lane in zip(modes,lanes)]
                    results = [f.result() for f in futures]
                assert signature(results[0]['turn']) == signature(results[1]['turn'])
                comparisons.append(dict(case=case,defaultOffParity=True,
                    moves={m:r['turn']['move'] for m,r in zip(modes,results)},
                    iterations={m:r['turn']['iterations'] for m,r in zip(modes,results)}))
                print('private case',i,'passed',flush=True)
            for i, mode in enumerate(('expansion','hard','late_commit')):
                result = probe(90+i,plan['faultCase'],mode,lanes[0])
                assert result['passed']
            wires = {}
            for mode, folder in (('parent',parent),('candidate',out/'candidate-package')):
                wires[mode] = wire(ROOT/plan['python'],folder,out/(mode+'-wire.jsonl'),plan['wireSeed'])
            row, = map(json.loads,(out/'candidate-wire.jsonl').read_text().splitlines())
            assert row['nativePolicyCommit']['enabled'] and not row['guards']
            for n,h in pins.items(): assert sha(ROOT/n) == h, n
            save(out/'review.json',dict(passed=True,package=receipt,comparisons=comparisons,
                faults=3,wires=wires,strengthEvidence=False,defaultOffParity=True))
        except BaseException as error:
            save(out/'failure.json',dict(error=repr(error)))
            raise


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path)
    main(parser.parse_args().plan.resolve())
