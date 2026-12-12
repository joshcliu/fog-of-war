"""Bounded local belief-only correctness and throughput diagnostic."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_observation_order import build


def read(path):return json.loads(Path(path).read_text())


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',choices=('prepare','parity','exact','timing'));parser.add_argument('--output',type=Path)
    args=parser.parse_args();plan=read(args.plan)
    if args.stage:
        try:
            if args.stage!='prepare':
                from benchmarks.misty_observation_order import checks_v2 as checks
                import fow_rust
                modules={str(Path(m.__file__).resolve()):sha(m.__file__)
                         for name,m in sys.modules.items() if name.startswith('fow_rust')
                         and getattr(m,'__file__',None)}
                save(args.output/'native-identity.json',dict(python=sys.version,modules=modules))
            if args.stage=='prepare':result=dict(passed=True,**build.prepare(plan))
            elif args.stage=='parity':
                result=checks.baseline_fingerprint(plan['paritySeed'])
            elif args.stage=='exact':result=checks.exact(plan)
            else:result=checks.timing(plan)
            save(args.output/'result.json',result)
        except BaseException as error:
            save(args.output/'failure.json',dict(passed=False,error=repr(error)));raise
        return
    assert plan['status']=='registered' and sys.platform=='darwin'
    with locked_job(args.plan) as job:
        target=ROOT/plan['build'];python=Path(job.runtime['pythonPath']);base=dict(job.env);pins={}
        def stage(label,kind,parent=False,seconds=180):
            job.env=dict(base)
            native=ROOT/plan['parentNative'] if parent else target/'native'
            source=ROOT/plan['source'] if parent else target/'source'
            job.env['PYTHONPATH']=os.pathsep.join(map(str,[native,source/'src',ROOT]))
            for path,h in pins.items():assert sha(path)==h
            folder=job.run(label,[python,__file__,'--plan',args.plan.resolve(),'--stage',kind,
                                 '--output',job.out/label],seconds)
            for path,h in pins.items():assert sha(path)==h
            if kind!='prepare':
                identity=read(folder/'native-identity.json')
                assert any(p.endswith('.so') for p in identity['modules'])
                for path,h in identity['modules'].items():
                    assert Path(path).is_relative_to(native.resolve()) and sha(path)==h
                    assert h==(plan['hashes'][str(Path(path).relative_to(ROOT))] if parent else pins[path])
            result=read(folder/'result.json');assert result['passed'];return result
        stage('prepare','prepare',True)
        job.env=dict(base,CARGO_TARGET_DIR=str(target/'target'))
        job.run('build',[python.parent/'maturin','build','--release','--locked','--offline',
                        '--interpreter',python,'--out',target/'wheels'],plan['buildSeconds'],cwd=target/'source/fow_rust')
        build.unpack(target)
        pins={str(p):sha(p) for directory in (target/'source',target/'native')
              for p in directory.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        save(job.out/'candidate-manifest.json',dict(hashes=pins,protocolSha256=sha(args.plan),
             defaultChanged=False,controllerIntegrated=False))
        parent=stage('parent-parity','parity',True);off=stage('candidate-default-off-parity','parity')
        assert parent==off,'Default-off native parity failed'
        exact=stage('exact-and-oracle','exact',seconds=plan['exactSeconds'])
        measured=stage('fixed-work-throughput','timing',seconds=plan['timingSeconds'])
        save(job.out/'gate.json',dict(completed=True,correct=exact['passed'],
            defaultOffParity=True,useful=measured['useful'],passed=measured['useful'],
            geometricSpeedup=measured['geometricSpeedup'],paired95Interval=measured['paired95Interval'],
            cases=[dict(id=c['id'],medianSpeedup=c['medianSpeedup']) for c in measured['cases']],
            newGames=0,controllerIntegrated=False,linuxValidated=False,strengthEvidence=False,
            defaultChanged=False,results={str(p.relative_to(job.out)):sha(p) for p in job.out.rglob('result.json')},
            next='Only an exact useful gain permits separately registered controller/deadline validation.'))


if __name__=='__main__':main()
