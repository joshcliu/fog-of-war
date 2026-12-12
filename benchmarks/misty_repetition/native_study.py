"""Locked isolated native build, parity, draw contracts and private seam replay."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_repetition import native_build as build


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['prepare','parity','draw','private','seed','reach'])
    p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        try:
            if a.stage=='prepare':result=dict(passed=True,changed=build.prepare(plan))
            elif a.stage=='parity':
                from benchmarks.misty_counterfactual_repair.checks import parity
                result=parity(plan['paritySeed'])
            elif a.stage=='draw':
                from benchmarks.misty_repetition.native_checks import run
                result=run(plan['contractSeed'])
            elif a.stage=='private':
                from benchmarks.misty_repetition.native_checks import private
                result=private(plan,ROOT)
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
        def stage(label,kind,parent=False):
            job.env=dict(base)
            paths=[ROOT/plan['parentNative'],ROOT/plan['source']/'src'] if parent else [target/'native',target/'source/src']
            job.env['PYTHONPATH']=os.pathsep.join(map(str,paths+[ROOT,ROOT/'vendor/mit-starter']))
            for path,h in pins.items():assert sha(path)==h
            folder=job.run(label,[python,__file__,'--plan',a.plan.resolve(),'--stage',kind,
                                  '--output',job.out/label],plan['childSeconds'])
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
             defaultEnabled=False,playingControllerIntegrated=False))
        parent=stage('native-parent','parity',True)
        off=stage('native-off','parity')
        assert parent==off,'Native default-off parity failed'
        seed=stage('seed-preservation','seed')
        reach=stage('counterfactual-oracle','reach')
        draws=stage('draw-contracts','draw')
        private=stage('private-expansion','private')
        save(job.out/'gate.json',dict(passed=True,defaultOffNativeParity=True,
             seedPreservation=seed['passed'],counterfactualOracle=reach['passed'],drawContracts=draws,
             private=private,resultHashes={str(f.relative_to(job.out)):sha(f) for f in job.out.rglob('result.json')},
             playingControllerIntegrated=False,fullTurnParityTested=False,linuxValidated=False,
             newGames=0,strengthEvidence=False,defaultChanged=False,
             next='Qualify private-ledger lifecycle in the full controller, then Linux preflight and fresh safety/strength games.'))


if __name__=='__main__':main()
