"""Registered Linux timing cohort: diagnostics, safety, then complete screens."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_validation.contracts import summarize


def schedule(plan, stage):
    names = list(plan['arms'])
    return [(arm, plan['arms'][arm][stage+'SeedStart']+pair, color)
            for pair in range(plan[stage]['gamesPerArm']//2)
            for arm in names[pair%len(names):]+names[:pair%len(names)]
            for color in ('black','white')]


def total(plan, stage, arm, games, audits, attempts):
    expected = [k for k in schedule(plan, stage) if k[0] == arm]
    result = summarize(games, audits, attempts, expected)
    result['screenPassed'] = stage=='screen' and not result['partial'] and result['cleanAudits'] and result['points']>=15
    result['goalComplete'] = False
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], diagnosticAttempts=[], stages={}, activeGame=None, promotion=False)
    def record(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat()); save(out/'progress.json', progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['afterJob'])
            prior = json.loads((ROOT/plan['priorProgress']).read_text())
            assert prior['status'].startswith('complete;') and len(prior['attempts'])==96
            assert all(a['status']=='completed' and a['returncode']==0 for a in prior['attempts'])
            review = json.loads((ROOT/plan['priorTerminalReview']).read_text())
            assert review['passed'] and review['terminalVerified'] and review['games']==96
            local = json.loads((ROOT/plan['localGate']).read_text()); assert local['passed'] and not local['strengthEvidence']
            assert local['studyProtocolSha256']==sha(args.plan)
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            parent = json.loads((ROOT/plan['frozenParent']).read_text())
            assert plan['bots']['parent']['flags'] == parent['flags']
            def verify():
                verify_files(plan); verify_files(manifest)
                verify_files(dict(expectedFilesSha256=parent['candidateFiles']))
            verify(); save(out/'protocol.json', plan); save(out/'hardware.json', hardware_gate())
            save(out/'frozen-candidates.json', dict(protocolSha256=sha(args.plan),
                parentIdentitySha256=sha(ROOT/plan['frozenParent']), manifestSha256=sha(ROOT/plan['manifest']),
                bots=plan['bots'], candidateFiles=plan['expectedFilesSha256'], defaultChanged=False))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            admission.wait('diagnostics'); results = {}
            for trial in plan['diagnostics']:
                verify(); folder = out/'diagnostics'/trial['id']
                entry = dict(id=trial['id'], status='running'); progress['diagnosticAttempts'].append(entry)
                record(status='diagnostics', activeDiagnostic=trial['id'])
                execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py', '--mode','off','--',
                    manifest['python'], ROOT/'benchmarks/misty_time_allocation/probe.py', '--plan', args.plan.resolve(),
                    *trial['args'], '--output', folder], folder, 0, timeout=60, slot_fd=slot)
                entry.update(status='completed' if execution['returncode']==0 else 'failed', **execution); record()
                assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
                results[trial['id']] = json.loads((folder/'result.json').read_text()); assert results[trial['id']]['passed']
            for seed in plan['paritySeeds']:
                assert results[f'parity-{seed}-parent']['fingerprint'] == results[f'parity-{seed}-off']['fingerprint']
            for index in range(len(plan['cases'])):
                group = {arm:results[f'case-{index}-{arm}'] for arm in ('parent',*plan['arms'])}
                assert all(v['before']==group['parent']['before'] and v['fingerprint']['roots']==group['parent']['fingerprint']['roots'] for v in group.values())
            verify(); save(out/'diagnostic-gate.json', dict(passed=True, processes=len(results), strengthEvidence=False))
            record(activeDiagnostic=None)
            for stage in plan['stageOrder']:
                games={n:[] for n in plan['arms']}; audits={n:[] for n in plan['arms']}; attempts={n:[] for n in plan['arms']}
                def tally():
                    totals={n:total(plan,stage,n,games[n],audits[n],attempts[n]) for n in plan['arms']}
                    save(out/(stage+'-summary.json'),dict(results=totals,games=games,audits=audits))
                    progress['stages'].update({stage+':'+n:v for n,v in totals.items()}); record()
                    return totals
                tally()
                for arm,seed,color in schedule(plan,stage):
                    verify(); hardware_gate(); label=f'{stage}-{arm}-{seed}-{color}'
                    record(status='waiting for host readiness',pendingGame=dict(stage=stage,arm=arm,seed=seed,color=color))
                    admission.wait(label)
                    entry=dict(stage=stage,arm=arm,seed=seed,color=color,status='running')
                    progress['attempts'].append(entry); attempts[arm].append(entry)
                    record(status=stage,activeGame=entry,pendingGame=None)
                    folder=out/'matches'/label
                    execution=run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                        manifest['python'],ROOT/'benchmarks/misty_time_allocation/match.py','--plan',args.plan.resolve(),
                        '--arm',arm,'--stage',stage,'--seed',seed,'--color',color,'--output',folder/'game'],
                        folder,0,timeout=plan[stage]['maxGameSeconds'],slot_fd=slot)
                    entry.update(status='completed' if execution['returncode']==0 else 'failed',**execution)
                    if (folder/'game/summary.json').exists(): games[arm].append(json.loads((folder/'game/summary.json').read_text())['games'][0])
                    if (folder/'game/audit.json').exists(): audits[arm].append(json.loads((folder/'game/audit.json').read_text()))
                    totals=tally()
                    assert execution['returncode']==0 and totals[arm]['cleanAudits'], 'Failure retained; no reroll'
                    assert execution['peakProcessTreeRssBytes']<6*1024**3
                    record(activeGame=None,admissionSecondsCharged=admission.waited)
                    print(stage,arm,json.dumps(totals[arm]),flush=True)
                assert all(not r['partial'] and r['cleanAudits'] for r in totals.values())
            verify()
            eligible=[n for n in plan['selectionOrder'] if totals[n]['screenPassed']]
            selected=min(eligible,key=lambda n:(-totals[n]['points'],plan['selectionOrder'].index(n))) if eligible else None
            record(status='complete; independent review and fresh multi-opponent validation required',selectedArm=selected,goalComplete=False)
    except BaseException as error:
        record(status='stopped; review required',error=repr(error)); raise


if __name__ == '__main__': main()
