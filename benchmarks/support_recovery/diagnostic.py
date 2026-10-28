"""Read referee files only to extract private views and recorded own moves."""
import json
from sketch5_parallel import ROOT, run_logged, save, sha

PARENT = ROOT / 'results/sketch5-reliability-repairs-2026-10-26'


def run(output, plan, slot_fd):
    progress = json.loads((PARENT / 'progress.json').read_text())
    if not progress['status'].startswith('complete;'):
        raise ValueError('Parent study is incomplete')
    cases = []
    for summary in sorted((PARENT / 'matches').glob('*/game/summary.json')):
        for game in json.loads(summary.read_text())['games']:
            first = next((i for i, m in enumerate(game['metrics']) if m.get('beliefInvalid')), None)
            if first is not None:
                cases.append((game['seed'], game['color'], first, summary, game))
    cases.sort(key=lambda row: (row[0], row[1]))
    selected = cases[:8]
    manifest = []
    for index, (seed, color, first, summary, game) in enumerate(selected):
        replay = summary.parent / game['replay']
        frames = json.loads(replay.read_text())['frames']
        lines = [f'{int(color == "white")} {66000 + index}']
        decisions = 0
        for i, frame in enumerate(frames[:-1]):
            lines.append('observe ' + frame[color])
            if (frame['ply'] % 2 == 0) == (color == 'white'):
                lines.append('solve')
                decisions += 1
                if decisions >= first + 5:
                    break
                lines.append('move ' + frames[i + 1]['move'])
        manifest.append({'case': index, 'seed': seed, 'color': color,
                         'source': str(replay.relative_to(ROOT)), 'sourceSha256': sha(replay),
                         'firstOriginalInvalidDecision': first, 'decisions': decisions,
                         'input': '\n'.join(lines) + '\n'})
    save(output / 'diagnostic-inputs.json', {'selection': plan['mechanismGate']['diagnostic'],
         'eligibleGames': len(cases), 'cases': manifest})
    reports = []
    for case in manifest:
        folder = output / 'diagnostic' / f'case-{case["case"]:02d}'
        execution = run_logged([output / 'preflight/recovery-probe'], folder, 0,
                              input_text=case['input'], slot_fd=slot_fd,
                              timeout=plan['mechanismGate']['maxCaseSeconds'])
        if execution['returncode']:
            raise ValueError('Private replay failed; preserve artifacts and review')
        rows = [json.loads(line) for line in (folder / 'stdout.txt').read_text().splitlines()]
        if len(rows) != case['decisions']:
            raise ValueError('Private replay did not finish every decision')
        max_seconds = max((m['supportRecoveryLastSeconds'] for m in rows), default=0.)
        if max_seconds > 1.25:
            raise ValueError('Recovery elapsed safety bound exceeded')
        reports.append({k: v for k, v in case.items() if k != 'input'} | {
            'recoveries': rows[-1]['supportRecoverySuccesses'] if rows else 0,
            'attempts': rows[-1]['supportRecoveryAttempts'] if rows else 0,
            'invalidDecisions': sum(m['beliefInvalid'] for m in rows),
            'maxRecoverySeconds': max_seconds,
            'lastErrors': sorted(set(m['supportRecoveryLastError'] for m in rows)),
            'execution': execution})
        save(output / 'diagnostic-progress.json', {'completed': len(reports), 'total': len(manifest),
                                                  'cases': reports})
        print('private recovery replay', case['seed'], case['color'], reports[-1], flush=True)
    result = {'complete': True, 'cases': reports, 'eligibleGames': len(cases),
              'recoveredCases': sum(r['recoveries'] > 0 for r in reports),
              'passesGate': any(r['recoveries'] > 0 for r in reports),
              'strengthEvidence': False,
              'caveat': 'Altered mock-search replay context; original timed support was not captured.'}
    save(output / 'diagnostic-summary.json', result)
    return result
