"""Forced real-worker stall, fresh safety, complete screen, gated confirmation."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate,run_logged,save,sha
from run_depth_eval import verify_files
from benchmarks.simulate import bootstrap_pairs
from benchmarks.misty_supervised.validate import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',stages={},promotion=False,attempts=[])
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan);m_path=ROOT/plan['baselineManifest'];m=json.loads(m_path.read_text());verify_files(m)
            gate=json.loads((ROOT/plan['mechanismGate']).read_text());assert gate['passed'] and gate['privateDecisions']==50
            validate(json.loads((ROOT/plan['faultCase']).read_text()))
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'frozen-candidate.json',dict(protocolSha256=sha(a.plan),manifestSha256=sha(m_path),manifest=m,
                flags=['--supervised'],candidateFiles=plan['expectedFilesSha256']))
            def execute(cmd,name,timeout):return run_logged(cmd,out/name,0,timeout=timeout,slot_fd=fd)
            checkpoint(status='forced native stall in real private worker')
            lib=out/'busy-fixture.so'
            r=execute(['cc','-shared','-fPIC','-O2',ROOT/'benchmarks/misty_pc_profile/profile.c','-o',lib],'fixture-build',60)
            if r['returncode']:raise RuntimeError('Fixture build failed')
            save(out/'fixture-manifest.json',dict(sourceSha256=sha(ROOT/'benchmarks/misty_pc_profile/profile.c'),binarySha256=sha(lib)))
            r=execute(['env',f'SUPERVISOR_FIXTURE_LIBRARY={lib}',m['python'],ROOT/'benchmarks/misty_supervised/fault_probe.py',
                '--case',ROOT/plan['faultCase'],'--seed',plan['faultSeed'],'--stockfish',m['stockfish'],
                '--output',out/'fault-replay'],'fault-process',300)
            if r['returncode']:raise RuntimeError('Real-worker forced-stall replay failed')
            rows=[json.loads(x) for x in (out/'fault-replay/decisions.jsonl').read_text().splitlines()]
            fault=json.loads((out/'fault-replay/summary.json').read_text())
            fault['discardedStalePackets']=sum(r['discardedStalePackets'] for r in rows)
            assert fault['supervisorCheckpoints']>=1 and fault['discardedStalePackets']>=1 and fault['emergencies']<=2
            save(out/'fault-gate.json',dict(passed=True,**fault));checkpoint(fault=fault)
            for stage in ('safety','screen','confirmation'):
                if stage=='confirmation' and not progress['stages']['screen']['advanced']:break
                spec=plan[stage];games=[];audits=[];checkpoint(status=stage)
                for seed in range(spec['seedPairs'][0],spec['seedPairs'][1]+1):
                    for color in ('black','white'):
                        verify_files(plan);verify_files(m);hardware_gate()
                        folder=f'matches/{stage}-{seed}-{color}'
                        attempt=dict(stage=stage,seed=seed,color=color,status='running')
                        progress['attempts'].append(attempt);checkpoint(activeGame=attempt)
                        r=execute([m['python'],ROOT/'benchmarks/misty_supervised/match.py','--manifest',m_path,
                            '--seed',seed,'--color',color,'--base',spec['base'],'--increment',spec['increment'],
                            '--max-plies',spec['maxPlies'],'--output',out/folder/'game'],folder,spec['maxGameSeconds'])
                        attempt['status']='completed' if not r['returncode'] else 'failed'
                        g=json.loads((out/folder/'game/summary.json').read_text())['games'][0]
                        au=json.loads((out/folder/'game/audit.json').read_text())
                        g['replay']=str((out/folder/'game'/g['replay']).relative_to(out));games.append(g);audits.append(au)
                        scores=[x['score'] for x in games];ci=bootstrap_pairs(games)
                        total=dict(games=len(games),expectedGames=spec['games'],points=sum(scores),
                            wins=scores.count(1.),draws=scores.count(.5),losses=scores.count(0.),
                            failures=sum(x['failure'] is not None for x in games),partial=len(games)!=spec['games'],
                            pairedBootstrap95=ci,emergencyDecisions=sum(x['emergencyDecisions'] for x in audits),
                            supervisorCheckpoints=sum(x['supervisorCheckpoints'] for x in audits),
                            discardedStalePackets=sum(x['stalePackets'] for x in audits),advanced=False)
                        clean=not any(x['overshoots'] or x['memoryViolations'] or x['missingMetrics'] or x['clockAnomalies'] or x['offTurnCpuTicks'] for x in audits)
                        if not total['partial'] and not total['failures'] and clean:
                            total['advanced']=stage=='screen' and total['points']>=15 or stage=='confirmation' and total['points']>=60 and ci is not None and ci[0]>.5
                        progress['stages'][stage]=total;save(out/(stage+'-summary.json'),dict(results=total,games=games,audits=audits))
                        checkpoint(activeGame=None);print(stage,total,flush=True)
                        if r['returncode']:raise RuntimeError('Match/clock/provenance failure; preserve and stop')
            verify_files(plan);verify_files(m);checkpoint(status='complete; no promotion')
    except BaseException as e:
        if progress.get('activeGame'):progress['activeGame']['status']='failed; no reroll'
        checkpoint(status='stopped; review required',error=repr(e));raise

if __name__=='__main__':main()
