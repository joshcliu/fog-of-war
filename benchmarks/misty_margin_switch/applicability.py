"""Predeclared private-history applicability; no referee outcome feedback."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def prepare(plan, out):
    private = out/'private'; private.mkdir()
    cases, skipped, origins = [], [], []
    for stream in plan['streams']:
        rows = [json.loads(s) for s in (ROOT/stream['metrics']).read_text().splitlines()]
        eligible = [r for r in rows if r['ply'] >= plan['minimumPly'] and r['source'] == 'search'
                    and not r['error'] and 2 <= len(r['roots']) <= 32]
        if not eligible:
            skipped.append(stream['id']); continue
        row = eligible[0]
        wire, own = {}, {}
        replay = read(ROOT/stream['replay'])
        for e in replay['protocol']['events']:
            if e['side'] != 'black' or e['ply'] > row['ply']: continue
            if e['direction'] == 'input' and len(e['text']) == 64 and set(e['text']) <= set('?-PNBRQKpnbrqk'):
                assert e['ply'] not in wire; wire[e['ply']] = e['text']
            elif e['direction'] == 'output' and e['text'].startswith('move ') and e['ply'] < row['ply']:
                assert str(e['ply']) not in own; own[str(e['ply'])] = e['text'].split()[1]
        assert set(wire) == set(range(row['ply']+1))
        feature = dict(privateInputsOnly=True, color='black', ply=row['ply'], roots=row['roots'],
                       observations=[wire[p] for p in range(row['ply']+1)], ownMoves=own,
                       originSnapshot=row['snapshot'], rootSubsetOnly=True, originalMainWorlds=row['currentWorlds'])
        path = private/(stream['id']+'.json'); save(path, feature)
        cases.append(str(path.relative_to(ROOT)))
        origins.append(dict(id=stream['id'], ply=row['ply'], roots=len(row['roots']), originalWorlds=row['currentWorlds']))
    child = dict(plan, cases=cases)
    save(out/'probe-plan.json', child)
    save(out/'private-seal.json', dict(cases=origins, skipped=skipped,
        hashes={p:sha(ROOT/p) for p in cases}, probePlanSha256=sha(out/'probe-plan.json'),
        refereeTruthUsed=False, outcomeFiltered=False))


def worker(plan, index, mode, out):
    seal = read(ROOT/plan['output']/'private-seal.json')
    assert sha(ROOT/plan['output']/'probe-plan.json') == seal['probePlanSha256']
    for path, digest in seal['hashes'].items(): assert sha(ROOT/path) == digest
    if mode == 'control':
        from benchmarks.misty_objective_trace.study import probe
        save(out/'result.json', probe(plan, index, False, out))
    else:
        from benchmarks.misty_margin_switch.study import worker as check
        check(plan, index, mode == 'switch', out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int)
    p.add_argument('--mode', choices=('control', 'off', 'switch'))
    p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = read(args.plan)
    if args.index is not None:
        worker(plan, args.index, args.mode, args.output); return
    with locked_job(args.plan) as job:
        prepare(plan, job.out)
        child_path = job.out/'probe-plan.json'; child = read(child_path)
        reports = []
        for index in range(len(child['cases'])):
            folders = {}
            for mode in ('control', 'off', 'switch'):
                label = f'{index}-{mode}'
                folders[mode] = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', child_path,
                    '--index', index, '--mode', mode, '--output', job.out/label], plan['caseSeconds'])
            fingerprints = {mode:read(folder/'fingerprint.json') for mode,folder in folders.items()}
            assert fingerprints['control'] == fingerprints['off'], 'Read-only default-off trace changed fixed work'
            result = read(folders['switch']/'result.json')
            if not result['switchEvents']:
                assert fingerprints['off'] == fingerprints['switch'], 'Flag changed inactive solve'
            reports.append(dict(index=index, feature=child['cases'][index],
                switchedPasses=len(result['switchEvents']),
                offMove=fingerprints['off']['move'], onMove=fingerprints['switch']['move'],
                policyChanged=fingerprints['off']['policy'] != fingerprints['switch']['policy'],
                finalMoveChanged=fingerprints['off']['move'] != fingerprints['switch']['move'],
                parityPassed=True))
        active = sum(row['switchedPasses'] > 0 for row in reports)
        changed = sum(row['finalMoveChanged'] for row in reports)
        passed = (len(reports) >= plan['minimumEligible'] and active >= plan['minimumActive']
                  and changed >= plan['minimumChanged'])
        save(job.out/'gate.json', dict(integrityPassed=True, applicabilityPassed=passed,
            eligibleCases=len(reports), activeCases=active, changedMoves=changed, cases=reports,
            refereeTruthUsed=False, newGames=0, strengthEvidence=False, playingControllerChanged=False,
            next='Pass permits a separate whole-turn diagnostic protocol; failure means no strength games or expanded cases.',
            limitations='Black private histories only; both colors still required for whole-turn safety. Fresh controller blueprints and recorded root subsets, not faithful historical timed replays or new strength evidence.'))


if __name__ == '__main__':
    main()
