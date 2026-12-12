"""Read-only runner checks with synthetic accounting and authentic saved replays."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_timing_validation.dispatch import LIMITS, STAGES, commands_for, select_completed, validate_binding
from benchmarks.misty_timing_validation.match import persist_result
from benchmarks.misty_time_allocation.study import schedule as source_schedule, total
from benchmarks.misty_validation.contracts import OPPONENTS, schedule
from benchmarks.misty_validation.harness import rejected


def read(path): return json.loads(Path(path).read_text())


def synthetic_source(source, scores):
    progress = dict(status='complete; synthetic test only', activeGame=None, pendingGame=None,
        attempts=[], stages={}, diagnosticAttempts=[dict(id=t['id'], status='completed', returncode=0) for t in source['diagnostics']])
    summaries = {}
    for stage in source['stageOrder']:
        groups = {n:[] for n in source['arms']}; audits = {n:[] for n in source['arms']}
        entries = {n:[] for n in source['arms']}
        for arm, seed, color in source_schedule(source, stage):
            index = len(groups[arm]); points = scores[arm] if stage == 'screen' else 0
            score = 1. if index < int(points) else .5 if index == int(points) and points % 1 else 0.
            game = dict(opponent=arm, seed=seed, color=color, score=score, failure=None,
                        result='1/2-1/2' if score == .5 else '1-0' if (score == 1) == (color == 'white') else '0-1')
            entry = dict(stage=stage, arm=arm, seed=seed, color=color, status='completed', returncode=0)
            groups[arm].append(game); audits[arm].append(dict(passed=True)); entries[arm].append(entry)
            progress['attempts'].append(entry)
        results = {n:total(source, stage, n, groups[n], audits[n], entries[n]) for n in source['arms']}
        summaries[stage] = dict(games=groups, audits=audits, results=results)
        progress['stages'].update({stage+':'+n:r for n,r in results.items()})
    eligible = [n for n in source['selectionOrder'] if scores[n] >= 15]
    progress['selectedArm'] = min(eligible, key=lambda n:(-scores[n], source['selectionOrder'].index(n))) if eligible else None
    return progress, summaries


def checks(plan):
    source = read(ROOT/plan['sourceProtocol']); roster = read(ROOT/plan['roster'])
    for scores, expected in [((14.5, 14.5, 14.5), None), ((15, 15, 15), 'conservative'),
                             ((17, 18, 19), 'aggressive'), ((17.5, 18, 18), 'moderate')]:
        progress, summaries = synthetic_source(source, dict(zip(source['arms'], scores)))
        assert select_completed(source, progress, summaries) == expected
    # None of these are real outcomes or a candidate selection.
    rejected_count = 0
    for damage in ('live', 'missing-other-arm', 'failed-attempt', 'failed-diagnostic', 'wrong-selection',
                   'forfeit', 'corrupt-score', 'audit-error', 'inflated-summary', 'duplicate'):
        p, s = deepcopy(progress), deepcopy(summaries)
        if damage == 'live': p['status'] = 'screen'
        elif damage == 'missing-other-arm': p['attempts'].pop()
        elif damage == 'failed-attempt': p['attempts'][0]['returncode'] = 1
        elif damage == 'failed-diagnostic': p['diagnosticAttempts'][0]['returncode'] = 1
        elif damage == 'wrong-selection': p['selectedArm'] = 'aggressive'
        elif damage == 'forfeit': s['screen']['games']['conservative'][0]['failure'] = 'white'
        elif damage == 'corrupt-score': s['screen']['games']['conservative'][0]['score'] = .75
        elif damage == 'audit-error': s['screen']['audits']['conservative'][0]['protocolErrors'] = ['bad']
        elif damage == 'inflated-summary': s['screen']['results']['conservative']['points'] = 24
        else: s['screen']['games']['conservative'][-1] = s['screen']['games']['conservative'][0]
        rejected(lambda: select_completed(source, p, s)); rejected_count += 1
    # Synthetic seeds only, not reserved or dispatched research seeds.
    bound = dict(status='registered', selectedArm='moderate', manifest=source['manifest'],
        resources=deepcopy(source['resources']), hostAdmission=deepcopy(source['hostAdmission']), stageOrder=list(STAGES),
        bots={'candidate':source['bots']['moderate'], **{o['id']:o for o in roster['opponents']}},
        opponents={n:{s+'SeedStart':9_000_000+10000*j+1000*i for i,s in enumerate(STAGES)} for j,n in enumerate(OPPONENTS)},
        goalRule=dict(pointsPerOpponent=18, gamesPerOpponent=24, allOpponents=True), confirmation=False, promotion=False,
        **deepcopy(LIMITS))
    full = validate_binding(bound, source, roster, 'moderate'); assert len(full) == 140
    manifest = read(ROOT/source['manifest'])
    for stage, opponent, seed, color in full:
        paths = [Path('/tmp/candidate-metrics'), Path('/tmp/opponent-metrics')]
        commands, specs = commands_for(ROOT, bound, manifest, opponent, stage, seed, color, paths)
        ci = int(color == 'black'); candidate = commands[ci]; other = commands[1-ci]
        assert candidate[candidate.index('--timing-profile')+1] == 'moderate'
        assert candidate[candidate.index('--seed')+1] == str(seed)
        assert other[other.index('--seed')+1] == str(seed+1_000_000)
        assert specs[color] == source['bots']['moderate']
        assert specs['white' if color == 'black' else 'black'] == bound['bots'][opponent]
    for damage in ('profile', 'opponent-flags', 'clocks', 'resources', 'threshold', 'omission', 'reused-seeds', 'promotion'):
        b = deepcopy(bound)
        if damage == 'profile': b['bots']['candidate']['flags'][-1] = 'aggressive'
        elif damage == 'opponent-flags': b['bots']['adaptive']['flags'].append('--aux-recovery')
        elif damage == 'clocks': b['screen']['base'] = 30
        elif damage == 'resources': b['resources']['concurrency'] = 2
        elif damage == 'threshold': b['goalRule']['pointsPerOpponent'] = 17.5
        elif damage == 'omission': b['opponents'].pop('misty-idle')
        elif damage == 'reused-seeds': b['opponents']['adaptive']['screenSeedStart'] = source['arms']['conservative']['screenSeedStart']
        else: b['promotion'] = True
        rejected(lambda:validate_binding(b, source, roster, 'moderate')); rejected_count += 1
    rejected(lambda:commands_for(ROOT, bound, manifest, 'adaptive', 'screen', -1, 'white', paths))
    return dict(passed=True, syntheticGames=96, syntheticScheduleEntries=140, newGames=0,
                corruptionsRejected=rejected_count+1, selectedRealCandidate=False)


def persistence(plan, item, out):
    data = ROOT/item['folder']; game = read(data/'summary.json')['games'][0]; replay = read(data/game['replay'])
    source = read(ROOT/item['sourceProtocol']); clock = source[item['stage']]
    color = game['color']; sides = [color, 'white' if color == 'black' else 'black']
    specs = dict(zip(sides, [source['bots'][n] for n in item['botNames']]))
    suffixes = ('-metrics.jsonl', '-opponent-metrics.jsonl')
    rows = {side:[json.loads(line) for line in (data/f"{game['seed']}-{color}{suffix}").read_text().splitlines()]
            for side,suffix in zip(sides,suffixes)}
    for case in ('clean', 'missing-row', 'failure', 'infrastructure'):
        dest = out/case; dest.mkdir()
        r, m = deepcopy(replay), deepcopy(rows)
        if case == 'missing-row': m[color].pop()
        if case == 'failure': r['failedSide'] = color
        if case == 'infrastructure': r['result'] = '*'
        # audit_pair reads both files, just as the actual match runner does.
        for side, suffix in zip(sides, suffixes):
            (dest/f"{game['seed']}-{color}{suffix}").write_text(''.join(json.dumps(row)+'\n' for row in m[side]))
        g, a = persist_result(dest, r, m, opponent=game['opponent'], seed=game['seed'], color=color,
                             seconds=game['seconds'], specs=specs, clock=clock)
        assert a['passed'] == (case == 'clean')
        assert read(dest/'summary.json')['games'] == [g] and read(dest/'audit.json') == a
        assert read(dest/g['replay']) == r
        if case == 'failure': assert a['candidateForfeits'] == 1
        if case == 'infrastructure': assert g['score'] is None
    return dict(passed=True, id=item['id'], decisions=sum(map(len, rows.values())),
                cleanReplayPreserved=True, failedReplayCopiesPreserved=3, newGames=0)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--case')
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    if a.case:
        result = checks(plan) if a.case == 'contracts' else persistence(plan, next(i for i in plan['fixtures'] if i['id'] == a.case), out/a.case)
        save(out/a.case/'result.json', result); return
    with locked_job(a.plan) as job:
        records = []
        for case in ('contracts', *[i['id'] for i in plan['fixtures']]):
            folder = job.run(case, [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--case', case], 120)
            records.append(read(folder/'result.json'))
        save(out/'gate.json', dict(passed=True, processes=len(records), newGames=0, strengthEvidence=False,
            decisions=sum(r.get('decisions', 0) for r in records),
            failedReplayCopiesPreserved=sum(r.get('failedReplayCopiesPreserved', 0) for r in records),
            invalidContractsRejected=records[0]['corruptionsRejected'],
            dispatchSourceSha256=sha(ROOT/'benchmarks/misty_timing_validation/study.py'),
            candidateBound=False, dispatchAuthorized=False))


if __name__ == '__main__': main()
