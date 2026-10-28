"""One paired diagnostic per preregistered, previously unused private history."""
import json
from sketch5_parallel import ROOT, run_logged, save, sha
from incremental_recovery.audit import audit_incremental, diagnostic_passed
from run_support_recovery_study import audit_support


def run(output, plan, slot_fd):
    manifest = []
    for index, case in enumerate(plan['mechanismGate']['cases']):
        replay = ROOT / case['source']
        if sha(replay) != case['sourceSha256']:
            raise ValueError('Held-out private history changed')
        frames = json.loads(replay.read_text())['frames']
        lines = []
        decisions = 0
        for i, frame in enumerate(frames[:-1]):
            lines.append('observe ' + frame[case['color']])
            if (frame['ply'] % 2 == 0) == (case['color'] == 'white'):
                lines.append('solve')
                decisions += 1
                if decisions >= case['decisionLimit']:
                    break
                lines.append('move ' + frames[i + 1]['move'])
        manifest.append({**case, 'case': index, 'decisions': decisions,
                         'privateInput': '\n'.join(lines) + '\n'})
    save(output / 'diagnostic-inputs.json', {'cases': manifest, 'strengthEvidence': False})
    reports = []
    for case in manifest:
        variants = {}
        order = ('restart', 'incremental') if case['case'] % 2 == 0 else ('incremental', 'restart')
        for name in order:
            folder = output / 'diagnostic' / f'case-{case["case"]:02d}-{name}'
            header = f'{int(case["color"] == "white")} {case["replaySeed"]} {int(name == "incremental")}\n'
            execution = run_logged([output / 'preflight/recovery-probe'], folder, 0,
                                  input_text=header + case['privateInput'], slot_fd=slot_fd,
                                  timeout=plan['mechanismGate']['maxCaseSeconds'])
            if execution['returncode']:
                raise ValueError('Held-out replay failed; retain evidence and stop')
            rows = [json.loads(line) for line in (folder / 'stdout.txt').read_text().splitlines()]
            if len(rows) != case['decisions']:
                raise ValueError('Private replay did not finish all decisions')
            audit = audit_incremental if name == 'incremental' else audit_support
            audit({'games': [{'metrics': rows}]})
            last = rows[-1]
            variants[name] = {'recoveries': last['supportRecoverySuccesses'],
                'resumedSuccesses': last.get('incrementalRecoveryResumedSuccesses', 0),
                'attempts': last['supportRecoveryAttempts'],
                'invalidDecisions': sum(m['beliefInvalid'] for m in rows),
                'resumes': last.get('incrementalRecoveryResumes', 0),
                'capacityBlocks': last.get('incrementalRecoveryCapacityBlocks', 0),
                'expiredEpisodes': last.get('incrementalRecoveryExpiredEpisodes', 0),
                'maxRecoverySeconds': max(m['supportRecoveryLastSeconds'] for m in rows),
                'lastErrors': sorted(set(m['supportRecoveryLastError'] for m in rows)),
                'execution': execution}
            print('held-out replay', case['sourceSeed'], case['color'], name, variants[name], flush=True)
        reports.append({k: v for k, v in case.items() if k != 'privateInput'} |
                       {'variants': variants, 'clean': True})
        save(output / 'diagnostic-progress.json', {'completed': len(reports), 'total': len(manifest),
                                                  'cases': reports})
    result = {'complete': True, 'cases': reports, 'passesGate': diagnostic_passed(reports),
              'strengthEvidence': False,
              'caveat': 'Mock-search timed replay, not captured original Pools or strength evidence; each mode may sample differently.'}
    save(output / 'diagnostic-summary.json', result)
    return result
