"""Three early-scan controls/compositions; finish all screens before selection."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_v1_opponents.study import summarize as old_summary


def schedule(plan,stage):
    names=list(plan['arms']);result=[]
    for pair in range(plan[stage]['gamesPerArm']//2):
        for name in names[pair%len(names):]+names[:pair%len(names)]:
            seed=plan['arms'][name][stage+'SeedStart']+pair
            result.extend((name,seed,color) for color in ('black','white'))
    return result


def summarize(games,audits,attempts,expected):
    result=old_summary(games,audits,attempts,expected)
    result.pop('favorableForProvisionalV1')
    result['screenPassed']=expected==24 and not result['partial'] and result['cleanAudits'] and result['points']>=15
    result['goalScoreReached']=expected==24 and not result['partial'] and result['cleanAudits'] and result['points']>=18
    result['privateEmergencyUses']=sum(a.get('privateEmergencyUses',0) for a in audits)
    result['guardRejections']=sum(a.get('guardRejections',0) for a in audits)
    result['shieldOverrides']=sum(a.get('shieldOverrides',0) for a in audits)
    result['captorOverrides']=sum(a.get('captorOverrides',0) for a in audits)
    return result


def select(totals,order):
    assert set(totals)==set(order)
    if any(r['partial'] or not r['cleanAudits'] for r in totals.values()):return None
    eligible=[n for n in order if totals[n]['screenPassed']]
    return min(eligible,key=lambda n:(-totals[n]['points'],order.index(n))) if eligible else None


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert plan['status']=='registered' and not plan['shadowEligible'] and len(plan['arms'])==3
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting',attempts=[],stages={},activeGame=None,pendingGame=None,promotion=False)
    def record(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['afterJob'])
            preflight=json.loads((ROOT/plan['preflightGate']).read_text())
            assert preflight['passed'] and preflight['protocolSha256']==sha(ROOT/plan['preflightProtocol'])
            local=json.loads((ROOT/plan['harnessGate']).read_text());assert local['passed'] and not local['strengthEvidence']
            assert local['cohortSha256']==sha(a.plan),'Harness validated a different cohort'
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            parent=json.loads((ROOT/plan['frozenParent']).read_text())
            assert parent['flags']==plan['bots']['parent']['flags']
            for arm in plan['arms']:
                assert plan['bots'][arm]['flags']==parent['flags']+plan['arms'][arm]['addedFlags']
                assert '--shadow-belief' not in plan['bots'][arm]['flags']
            def verify():
                verify_files(plan);verify_files(manifest)
                verify_files(dict(expectedFilesSha256=parent['candidateFiles']))
            verify();save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate())
            save(out/'frozen-candidates.json',dict(protocolSha256=sha(a.plan),
                manifestSha256=sha(ROOT/plan['manifest']),parentIdentitySha256=sha(ROOT/plan['frozenParent']),
                candidates={n:dict(flags=plan['bots'][n]['flags'],adapter=plan['bots'][n]['adapter']) for n in plan['arms']},
                candidateFiles=plan['expectedFilesSha256'],defaultChanged=False))
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            # The short fixed-work composition checks run sequentially under
            # one admitted mechanism group, before any timed game. This does
            # not change the separate per-game admission contract.
            admission.wait('composition-preflight')
            mechanism={}
            composition=json.loads((ROOT/plan['compositionProtocol']).read_text())
            progress['diagnosticAttempts']=[]
            for item in composition['attempts']:
                verify();folder=out/'composition-preflight'/item['id']
                diagnostic=dict(id=item['id'],status='running')
                progress['diagnosticAttempts'].append(diagnostic)
                record(status='composition preflight',activeDiagnostic=item['id'])
                execution=run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode','off','--',manifest['python'],ROOT/'benchmarks/misty_early_guard/composition_probe.py',
                    '--plan',ROOT/plan['compositionProtocol'],*item['args'],
                    '--stockfish',manifest['stockfish'],'--output',folder],folder,0,
                    timeout=item['timeoutSeconds'],slot_fd=slot)
                diagnostic.update(status='completed' if execution['returncode']==0 else 'failed',**execution)
                record()
                assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
                result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                mechanism[item['id']]=result
            for family in ('shield','captor'):
                assert mechanism[family+'-parent']['fingerprint']==mechanism[family+'-off']['fingerprint']==mechanism[family+'-on']['fingerprint']
                traces=[json.loads((out/'composition-preflight'/(family+'-depletion-'+variant)/'continuation.json').read_text()) for variant in ('parent','on')]
                assert [r['move'] for r in traces[0]['decisions']]==[r['move'] for r in traces[1]['decisions']]
                assert traces[0]['frames']==traces[1]['frames']
            save(out/'composition-gate.json',dict(passed=True,processes=len(mechanism),strengthEvidence=False))
            record(activeDiagnostic=None)
            for stage in plan['stageOrder']:
                games={n:[] for n in plan['arms']};audits={n:[] for n in plan['arms']};attempts={n:[] for n in plan['arms']}
                spec=plan[stage]
                def summarize_stage():
                    totals={n:summarize(games[n],audits[n],attempts[n],spec['gamesPerArm']) for n in plan['arms']}
                    save(out/(stage+'-summary.json'),dict(results=totals,games=games,audits=audits))
                    progress['stages'].update({stage+':'+n:r for n,r in totals.items()});record()
                    return totals
                summarize_stage()
                for arm,seed,color in schedule(plan,stage):
                    verify();hardware_gate();label=f'{stage}-{arm}-{seed}-{color}'
                    record(status='waiting for host readiness',activeGame=None,pendingGame=dict(stage=stage,arm=arm,seed=seed,color=color))
                    admission.wait(label)
                    entry=dict(stage=stage,arm=arm,seed=seed,color=color,status='running')
                    attempts[arm].append(entry);progress['attempts'].append(entry)
                    record(status=stage,activeGame=entry,pendingGame=None)
                    folder=out/'matches'/label
                    execution=run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                        '--mode','off','--',manifest['python'],ROOT/'benchmarks/misty_early_guard/strength_match.py',
                        '--plan',a.plan.resolve(),'--arm',arm,'--stage',stage,'--seed',seed,
                        '--color',color,'--output',folder/'game'],folder,0,
                        timeout=spec['maxGameSeconds'],slot_fd=slot)
                    entry.update(status='completed' if execution['returncode']==0 else 'failed',
                                 returncode=execution['returncode'],peakRssBytes=execution['peakProcessTreeRssBytes'])
                    if (folder/'game/summary.json').exists() and (folder/'game/audit.json').exists():
                        game=json.loads((folder/'game/summary.json').read_text())['games'][0]
                        game['replay']=str((folder/'game'/game['replay']).relative_to(out))
                        games[arm].append(game);audits[arm].append(json.loads((folder/'game/audit.json').read_text()))
                    totals=summarize_stage()  # Preserve every result before applying gates.
                    assert execution['returncode']==0 and totals[arm]['cleanAudits'],'Preserved failure; review required'
                    assert execution['peakProcessTreeRssBytes']<6*1024**3
                    record(activeGame=None,admissionSecondsCharged=admission.waited)
                    print(stage,arm,json.dumps(totals[arm]),flush=True)
                assert all(not r['partial'] and r['cleanAudits'] for r in totals.values())
            verify();selected=select(totals,plan['selectionOrder'])
            record(status='complete; fresh locked multi-opponent validation required',selectedArm=selected,
                   oldConfirmationResumed=False,goalComplete=False)
    except BaseException as exc:
        record(status='stopped; review required',error=repr(exc));raise


if __name__=='__main__':main()
