"""Build, mechanism gate, safety, screen, conditional confirmation. No promotion."""
from datetime import datetime,timezone
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate,run_logged,save,sha
from run_depth_eval import verify_files
from benchmarks.simulate import bootstrap_pairs

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',startedAt=datetime.now(timezone.utc).isoformat(),stages={},promotion=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            native=json.loads((ROOT/plan['nativeGate']).read_text());assert native['passed']
            verify_files(json.loads((ROOT/plan['upstreamManifest']).read_text()))
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'provenance.json',dict(protocolSha256=sha(a.plan),expectedFilesSha256=plan['expectedFilesSha256']))
            mechanism_end=time.monotonic()+plan['initialMechanismWallSeconds']
            def execute(cmd,folder,timeout):
                return run_logged(cmd,out/folder,0,timeout=timeout,slot_fd=fd)
            checkpoint(status='isolated build')
            install=ROOT/plan['buildDirectory']
            r=execute([sys.executable,ROOT/'benchmarks/misty_deadline_contract/build.py',install],'build',min(1800,mechanism_end-time.monotonic()))
            if r['returncode']:raise RuntimeError('Build failed; no validation or games')
            manifest_path=install/'manifest.json';m=json.loads(manifest_path.read_text());verify_files(m)
            save(out/'installation-manifest.json',m)
            baseline=json.loads((ROOT/plan['baselineManifest']).read_text());verify_files(baseline)
            checkpoint(status='frozen V6 fault comparison')
            r=execute([baseline['python'],ROOT/'benchmarks/misty_deadline_contract/fault_probe.py',
                '--plan',a.plan,'--package','benchmarks.misty_king_guard',
                '--stockfish',baseline['stockfish'],'--output',out/'baseline-faults.json'],
                'baseline-fault-probe',max(.1,mechanism_end-time.monotonic()))
            if r['returncode']:raise RuntimeError('Baseline fault diagnostic failed; stop')
            checkpoint(status='frozen V6 private comparison')
            r=execute([baseline['python'],ROOT/'benchmarks/misty_uci/decision_probe.py',
                '--plan',a.plan,'--package','benchmarks.misty_king_guard',
                '--stockfish',baseline['stockfish'],'--output',out/'baseline-decisions.json'],
                'baseline-probe',max(.1,mechanism_end-time.monotonic()))
            if r['returncode']:raise RuntimeError('Baseline diagnostic integrity failure; stop')
            checkpoint(status='mechanism checks')
            r=execute([m['python'],ROOT/'benchmarks/misty_deadline_contract/preflight.py','--plan',a.plan,
                '--manifest',manifest_path,'--output',out/'mechanism'],'preflight',max(.1,mechanism_end-time.monotonic()))
            if r['returncode']:raise RuntimeError('Mechanism check failed; no games or diagnostic rerolls')
            gate=json.loads((out/'mechanism/gate.json').read_text());progress['mechanism']=gate
            if not gate['passed']:raise RuntimeError('Mechanism gate failed')
            checkpoint(status='default-off fixed-work parity')
            parity=[]
            for seed in range(plan['diagnosticSeed'],plan['diagnosticSeed']+2):
                values=[]
                for label,manifest in [('frozen',baseline),('new-default-off',m)]:
                    folder=f'parity-{seed}-{label}'
                    r=execute([manifest['python'],ROOT/'benchmarks/misty_uci/multiroot_probe.py','--bounded',
                        '--case',ROOT/plan['parityCase'],'--seed',seed,'--stockfish',manifest['stockfish']],folder,120)
                    if r['returncode']:raise RuntimeError('Default-off fixed-work probe failed')
                    values.append(json.loads((out/folder/'stdout.txt').read_text().strip().splitlines()[-1]))
                assert values[0]==values[1], 'Default-off playing path changed'
                parity.append(dict(seed=seed,matched=True,roots=values[0]['roots'],iterations=values[0]['iterations']))
            checkpoint(defaultOffParity=parity)
            verify_files(m);verify_files(plan)
            save(out/'frozen-candidate.json',dict(manifestSha256=sha(manifest_path),manifest=m,flags=['--bounded','--king-guard','--deadline-contract']))
            for stage in ('safety','screen','confirmation'):
                if stage=='confirmation' and not progress['stages']['screen']['advanced']:break
                spec=plan[stage];games=[];audits=[];checkpoint(status=stage)
                for seed in range(spec['seedPairs'][0],spec['seedPairs'][1]+1):
                    for color in ('black','white'):
                        verify_files(plan);verify_files(m);hardware_gate()
                        folder=f'matches/{stage}-{seed}-{color}'
                        checkpoint(activeGame=dict(stage=stage,seed=seed,color=color))
                        r=execute([m['python'],ROOT/'benchmarks/misty_deadline_contract/match.py','--manifest',manifest_path,
                            '--seed',seed,'--color',color,'--base',spec['base'],'--increment',spec['increment'],
                            '--max-plies',spec['maxPlies'],'--output',out/folder/'game'],folder,spec['maxGameSeconds'])
                        g=json.loads((out/folder/'game/summary.json').read_text())['games'][0]
                        au=json.loads((out/folder/'game/audit.json').read_text())
                        g['replay']=str((out/folder/'game'/g['replay']).relative_to(out));games.append(g);audits.append(au)
                        scores=[x['score'] for x in games];ci=bootstrap_pairs(games)
                        total=dict(games=len(games),expectedGames=spec['games'],points=sum(scores),
                            wins=scores.count(1.),draws=scores.count(.5),losses=scores.count(0.),
                            failures=sum(x['failure'] is not None for x in games),partial=len(games)!=spec['games'],
                            pairedBootstrap95=ci,emergencyDecisions=sum(x['emergencyDecisions'] for x in audits),
                            completedPolicyRetained=sum(x['completedPolicyRetained'] for x in audits),
                            retainedCommitDecisions=sum(x['retainedCommitDecisions'] for x in audits),
                            kingGuardCompleted=sum(x['kingGuardCompleted'] for x in audits),
                            kingGuardOverrides=sum(x['kingGuardOverrides'] for x in audits),advanced=False)
                        if not total['partial'] and not total['failures']:
                            total['advanced']=stage=='screen' and total['points']>=15 or stage=='confirmation' and total['points']>=60 and ci is not None and ci[0]>.5
                        progress['stages'][stage]=total;save(out/(stage+'-summary.json'),dict(results=total,games=games,audits=audits))
                        checkpoint(activeGame=None);print(stage,total,flush=True)
                        if r['returncode']:raise RuntimeError('Match/integrity/clock/provenance failure; stop')
            checkpoint(status='complete; no promotion')
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise
if __name__=='__main__':main()
