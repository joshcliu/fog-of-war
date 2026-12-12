"""Frozen two-arm correctness cohort, gates first and sequential games afterward."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import run_logged,hardware_gate,save
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_seed_once import build


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    a=p.parse_args();plan=read(a.plan)
    assert read(ROOT/plan['packageParityGate'])['passed']
    prior=read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert prior['status']=='completed' and prior['exitCode']==0
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting for compute',attempts=[],stages={},eligible=[],selected=None)
    def record(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan);save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            manifest=read(ROOT/plan['manifest']);python=Path(manifest['python'])
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            pins={}
            def verify():
                verify_files(plan)
                for path,digest in pins.items():assert sha(ROOT/path)==digest,path
            def run(label,cmd,timeout=120):
                verify();record(status='waiting for host readiness',active=None,pending=label)
                admission.wait(label)
                attempt=dict(id=label,status='running');progress['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                execution=run_logged(cmd,out/label,0,timeout=timeout,slot_fd=slot)
                attempt.update(execution,status='completed' if execution['returncode']==0 else 'failed');record(active=None)
                assert execution['returncode']==0,label
                assert execution['peakProcessTreeRssBytes']<plan['resources']['aggregateRssGateGiB']*1024**3,label
                verify();return out/label
            def probe(label,arm,kind,seed,index=0,enabled=False):
                cmd=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                    ROOT/'benchmarks/misty_seed_once/probe.py','--plan',a.plan.resolve(),
                    '--arm',arm,'--kind',kind,'--seed',seed,'--index',index,'--output',out/label]
                if enabled:cmd.append('--enabled')
                folder=run(label,cmd);r=read(folder/'result.json');assert r['passed'];return r
            cli=run('cli-contract',[python,ROOT/'benchmarks/misty_seed_once/cli_checks.py',
                '--output',out/'cli-contract/result.json'])
            assert read(cli/'result.json')['passed']
            # Both isolated builds are immutable once their manifests are written.
            for arm,spec in plan['arms'].items():
                record(status='preparing isolated source',active=arm)
                build.prepare(dict(plan,**spec))
                target=ROOT/spec['build'];toolchain=ROOT/'.build/misty-5ba2c31-v1'
                env=['env',f'CARGO_HOME={toolchain}/cargo',f'RUSTUP_HOME={toolchain}/rustup',
                    'CARGO_BUILD_JOBS=2','RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1','MALLOC_ARENA_MAX=2',
                    f'CARGO_TARGET_DIR={target}/target',f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
                run('build-'+arm,[*env,python.parent/'maturin','build','--release','--locked','--offline',
                    '--manifest-path',target/'source/fow_rust/Cargo.toml','--interpreter',python,
                    '--out',target/'wheels'],plan['buildSeconds'])
                build.unpack(target)
                hashes={str(f.relative_to(ROOT)):sha(f) for folder in (target/'source',target/'native')
                    for f in folder.rglob('*') if f.is_file() and '__pycache__' not in f.parts}
                pins.update(hashes);save(out/(arm+'-manifest.json'),dict(hashes=hashes,defaultEnabled=False,
                    flags=['FOW_EQ_SEED_ONCE=1']+(['FOW_EQ_CF_REACH=1'] if spec['combined'] else [])))
            wire=run('startup-wire',[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                python,ROOT/'benchmarks/misty_seed_once/startup.py','--plan',a.plan.resolve(),
                '--output',out/'startup-wire'],plan['startupSeconds'])
            assert read(wire/'result.json')['passed']
            base=probe('native-parent','parent','native-parity',plan['nativeSeed'])
            for arm in plan['arms']:
                off=probe('native-'+arm+'-off',arm,'native-parity',plan['nativeSeed'])
                assert off['cases']==base['cases'],'Default-off native parity failed'
                probe('contracts-'+arm,arm,'contracts',plan['contractSeed'])
            probe('reach-oracle','combined','oracle',plan['oracleSeed'])
            probe('private-partition','combined','partition',plan['partitionSeed'])
            development=[]
            for i in range(len(plan['cases'])):
                seed=plan['privateSeed']+i
                control=probe(f'private-{i}-parent','parent','private',seed,i)
                for arm in plan['arms']:
                    off=probe(f'private-{i}-{arm}-off',arm,'private',seed,i)
                    assert off['fingerprint']==control['fingerprint'],'Default-off controller parity failed'
                    on=probe(f'private-{i}-{arm}-on',arm,'private',seed,i,True)
                    assert on['visitedStateChanges']==0
                    development.append(dict(case=i,arm=arm,oldResets=control['visitedStateChanges'],
                        preservedCalls=on['visitedSeedCalls'],newResets=on['visitedStateChanges']))
            assert any(d['oldResets']>0 for d in development),'No old reset reproduced; no strength games'
            save(out/'preflight-gate.json',dict(passed=True,defaultOffParity=True,development=development,
                nativeAndPartitionContracts=True,cliAndWireContracts=True,strengthEvidence=False,hashes=pins))
            # One predeclared cohort. Both screens finish before any selection.
            for arm,spec in plan['arms'].items():
                child=dict(plan,opponents=['parent'],bots={
                    'candidate':dict(plan['candidate'],flags=plan['candidate']['flags']+
                        ['--seed-once','--correctness-plan',str(a.plan.resolve()),'--correctness-arm',arm]),
                    'parent':plan['parent']})
                child_path=out/(arm+'-matches.json');save(child_path,child)
                pins[str(child_path.relative_to(ROOT))]=sha(child_path)
                for phase,count,start,stage in [('safety-short',4,spec['safetySeed'],'smoke'),
                    ('safety-normal',4,spec['safetySeed']+2,'screen'),('screen',24,spec['screenSeed'],'screen')]:
                    group=arm+'-'+phase
                    progress['stages'][group]=dict(games=0,expectedGames=count,points=0.,wins=0,draws=0,losses=0,failures=0,partial=True)
                    records=[]
                    for i in range(count//2):
                        for color in ('white','black'):
                            seed=start+i;label=f'{group}-{seed}-{color}'
                            folder=out/label/'game'
                            cmd=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                                ROOT/'benchmarks/misty_seed_once/match.py','--plan',child_path,
                                '--opponent','parent','--stage',stage,'--seed',seed,'--color',color,'--output',folder]
                            try:run(label,cmd,plan[stage]['maxGameSeconds'])
                            except BaseException:
                                progress['stages'][group]['failures']+=1;record();raise
                            g=read(folder/'summary.json')['games'][0];audit=read(folder/'audit.json')
                            assert audit['passed'] and not g['failure'] and g['score'] is not None
                            records.append({k:v for k,v in g.items() if k!='metrics'})
                            s=progress['stages'][group];s.update(games=len(records),points=sum(g['score'] for g in records),
                                wins=sum(g['score']==1 for g in records),draws=sum(g['score']==.5 for g in records),
                                losses=sum(g['score']==0 for g in records),partial=len(records)<count)
                            save(out/(group+'-games.json'),records);record()
                    if phase=='screen' and progress['stages'][group]['points']>=15:progress['eligible'].append(arm)
            verify()
            if progress['eligible']:
                progress['selected']=max(progress['eligible'],key=lambda arm:(progress['stages'][arm+'-screen']['points'],arm=='combined'))
            save(out/'gate.json',dict(passed=True,eligible=progress['eligible'],selected=progress['selected'],
                stages=progress['stages'],defaultChanged=False,uploaded=False,confirmationLaunched=False,
                next='Audit closed games; selected candidate still needs fresh cross-opponent checks and release validation.'))
            record(status='completed; no automatic promotion or confirmation')
    except BaseException as error:
        record(status='failed; preserve evidence and stop for review',error=repr(error),active=None);raise


if __name__=='__main__':main()
