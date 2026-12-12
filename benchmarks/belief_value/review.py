"""Passive verification of closed fetched corpus artifacts, without bot compute."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); p.add_argument('--partial', action='store_true')
    p.add_argument('--failed-study', action='store_true')
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    from benchmarks.belief_value.audit import game, check_hashes, private_record
    from benchmarks.continuation_value.worker_v3 import transcript
    from benchmarks.continual_search.startup_admission import audit as startup_audit
    local = {name: sha(ROOT/name) for name in plan['hashes']}
    assert local == plan['hashes']
    manifest = read(out/'manifest.json'); before = read(out/'inputs-before.json')
    assert manifest['protocolSha256'] == sha(a.plan) and before == manifest['hashes']
    assert all(before[k] == v for k, v in (plan['hashes'] | plan['remoteHashes']).items())
    if (out/'inputs-after.json').exists(): assert before == read(out/'inputs-after.json')
    hw = read(out/'hardware.json'); cpus = [x for lane in hw['lanes'] for x in lane]
    assert len(cpus) == len(set(cpus)) == 4*hw['workers'] and hw['workers'] <= 32
    qualifications = []; games = []; failures = []; paths = []; private_turns = 0; max_log = 0.
    for stage in ('qualification', 'smoke', 'parents'):
        for index, spec in enumerate(plan[stage]):
            folder = out/(stage+'-'+spec['id']); ep = folder/'execution.json'
            if not ep.exists():
                assert a.partial or a.failed_study, 'Missing completed execution: '+str(folder)
                assert not folder.exists() or a.partial, 'Incomplete admitted task'
                continue
            execution = read(ep)
            assert execution['stage'] == stage and execution['index'] == index and execution['spec'] == spec
            assert execution['cpus'] == hw['lanes'][execution['lane']]
            if not execution['ok']:
                assert a.failed_study and stage == 'parents'
                replay = read(folder/'replay.json'); summary = read(folder/'summary.json')
                assert execution['returncode'] == 1 and not execution['timedOut']
                assert len(replay['frames']) == 1 and replay['failedSide'] == 'white'
                assert replay['result'] == '0-1' and summary['failedSide'] == 'white'
                assert replay['privateDiagnostics']['white'].strip() == 'obscuro: Stockfish deadline'
                assert replay['reason'] == 'Bot startup failed: Bot exited before completing startup'
                assert [e['text'] for e in replay['protocol']['events']] == ['fow', 'w 180 2']
                paths.append(folder/'startup-admission.jsonl')
                failures.append(dict(id=spec['id'], reason=replay['reason'], phase='initialization',
                                     diagnostic=replay['privateDiagnostics']['white'].strip()))
                continue
            assert execution['returncode'] == 0 and not execution['timedOut']
            if plan.get('workerThpOff'):
                assert read(folder/'process-policy.json') == dict(thpDisabled=True, state=1)
                command = execution['command']; flag = command.index('--mode')
                assert command[flag+1:flag+3] == ['off', '--']
            if stage == 'qualification':
                replay = read(ROOT/spec['replay']); expected = transcript(replay, spec['side'], spec['ply'])
                off, on = [read(folder/k/'decision.json') for k in ('off', 'on')]
                for response in (off, on):
                    row = response['row']
                    assert row['source'] == 'search' and row['iterations'] == 16
                    assert not row['searchInterrupted'] and not row['error']
                    assert response['seconds'] <= row['budgetSeconds']+.3
                    assert response['move'] in response['legal']
                assert off['fixedSearch'] == on['fixedSearch']
                for key in ('roots', 'digest', 'snapshot', 'currentWorlds'):
                    assert off['row'][key] == on['row'][key]
                for arm in ('off', 'on'):
                    rpc = [json.loads(s) for s in (folder/arm/'private-rpc.jsonl').read_text().splitlines()]
                    inputs = [r['value'] for r in rpc if r['direction'] == 'input']
                    assert inputs == [dict(side=spec['side']), dict(op='restore', seconds=120., **expected),
                                      dict(op='play', clock=180., increment=2., iterations=16), dict(op='close')]
                    assert read(folder/arm/'exit.json')['returncode'] == 0
                record = check_hashes(folder/'on/belief.jsonl', [on['row']])[0]
                private_record(record, on['row'], replay['frames'][spec['ply']][spec['side']], spec['side'])
                assert read(folder/'on/negative-controls.json') == ['view','action','indices','board','rng','raw']
                qualifications.append(dict(id=spec['id'], sampleSize=len(record['boards']),
                    loggingSeconds=on['row']['beliefLogging']['seconds'], rawValue=on['fixedSearch']['value'],
                    selectedOff=off['move'], selectedOn=on['move']))
            else:
                replay = read(folder/'replay.json')
                metrics = {s: [json.loads(t) for t in (folder/(s+'-metrics.jsonl')).read_text().splitlines()]
                           for s in ('white', 'black')}
                kinds = dict(white='v5' if spec['white'] else spec['opponent'],
                             black=spec['opponent'] if spec['white'] else 'v5')
                private = {s: check_hashes(folder/(s+'-belief.jsonl'), metrics[s]) for s in kinds if kinds[s] == 'v5'}
                checked = game(replay, metrics, private, kinds, plan, smoke=stage == 'smoke')
                prior = read(folder/'audit.json')
                assert all(prior[k] == v for k, v in checked.items())
                summary = read(folder/'summary.json'); assert all(summary[k] == v for k,v in spec.items())
                assert summary['result'] == replay['result'] and not summary['failedSide']
                games.append(summary); paths.append(folder/'startup-admission.jsonl')
                private_turns += checked['loggedDecisions']; max_log = max(max_log, checked['maxLoggingSeconds'])
    parent = [g for g in games if g['stage'] == 'parents']
    if not a.partial:
        terminal = read(out/'terminal.json')
        assert terminal['failed'] == a.failed_study and terminal['provenancePassed']
        assert len(qualifications) == len(plan['qualification'])
        if not a.failed_study:
            assert len(games) == len(plan['smoke'])+len(plan['parents'])
            assert len({g['family'] for g in parent}) == 192
            assert sum(g['censored'] for g in parent) <= .05*len(parent)
        else:
            assert failures
    report = dict(passed=True, partial=a.partial, study=plan['id'], localPins=len(local),
        remotePins=len(before), closedQualifications=qualifications,
        smokeGames=sum(g['stage']=='smoke' for g in games), parentGames=len(parent),
        parentCensored=sum(g['censored'] for g in parent), failures=failures,
        studyPassed=False if failures else (None if a.partial else True), privateTurns=private_turns,
        maxLoggingSeconds=max_log, modelTrained=False, strengthEvidence=False,
        startup=startup_audit(paths, 2) if paths else None)
    with a.output.open('x') as handle: json.dump(report, handle, indent=2); handle.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('closedQualifications','startup')}, indent=2))


if __name__ == '__main__': main()
