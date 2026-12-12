"""Locked native integration contracts; no controller, Stockfish or games."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_information_cost import build


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['prepare','parity','cost','seed','reach'])
    p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            if a.stage=='prepare':result=dict(passed=True,changed=build.prepare(plan))
            elif a.stage=='parity':
                from benchmarks.misty_counterfactual_repair.checks import parity
                result=parity(plan['paritySeed'])
            elif a.stage=='cost':
                from benchmarks.misty_information_cost.native_checks import run
                result=run(plan['contractSeed'])
            elif a.stage=='seed':
                from benchmarks.misty_seed_once.checks import run
                result=run(plan['seedRepairSeed'])
            else:
                from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks
                result=native_oracle_checks(plan['reachOracleSeed'])
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    assert read(ROOT/plan['priorGate'])['passed']
    with locked_job(a.plan) as job:
        target=ROOT/plan['build'];python=Path(job.runtime['pythonPath']);base=dict(job.env);pins={}
        def stage(label,kind,parent=False,timeout=120):
            job.env=dict(base)
            paths=[ROOT/plan['source']/'src'] if parent else [target/'native',target/'source/src']
            job.env['PYTHONPATH']=os.pathsep.join(map(str,paths+[ROOT]))
            for path,h in pins.items():assert sha(path)==h
            folder=job.run(label,[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,
                                  '--output',job.out/label],timeout)
            for path,h in pins.items():assert sha(path)==h
            result=read(folder/'result.json');assert result['passed'];return result
        stage('prepare','prepare',True)
        job.env=dict(base,CARGO_TARGET_DIR=str(target/'target'))
        job.run('build',[python.parent/'maturin','build','--release','--locked','--offline',
                        '--interpreter',python,'--out',target/'wheels'],plan['buildSeconds'],
                        cwd=target/'source/fow_rust')
        build.unpack(target)
        pins={str(f):sha(f) for directory in (target/'source',target/'native')
              for f in directory.rglob('*') if f.is_file() and '__pycache__' not in f.parts}
        save(job.out/'candidate-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),
             parentNative=job.runtime['nativeModuleHashes'],defaultEnabled=False,controllerIntegrated=False))
        parent=stage('native-parent','parity',True)
        off=stage('native-off','parity')
        assert parent==off,'Native default-off parity failed'
        seed=stage('seed-preservation','seed')
        reach=stage('counterfactual-oracle','reach')
        costs=stage('persistent-cost','cost')
        save(job.out/'gate.json',dict(passed=True,defaultOffNativeParity=True,
             seedPreservation=seed['passed'],counterfactualOracle=reach['passed'],costContracts=costs,
             resultHashes={str(f.relative_to(job.out)):sha(f) for f in job.out.rglob('result.json')},
             controllerIntegrated=False,fullTurnParityTested=False,linuxValidated=False,
             newGames=0,strengthEvidence=False,defaultChanged=False,
             next='Preregister controller integration with exact-count eligibility, partition batching, interruption handling and fresh private-history checks before games.'))


if __name__=='__main__':main()
