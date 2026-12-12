"""Reconstruct closed native-exchange safety or screen evidence from raw files."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_capacity_early.terminal_review import replay_truth


def read(path):
    return json.loads(Path(path).read_text())


def check_game(values, spec, target, strength):
    replay, groups, summary, recorded = values
    replay_truth(replay, spec)
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    startup = audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
    result = replay['result']
    score = .5 if result == '1/2-1/2' else float(result == (
        '1-0' if spec['color'] == 'white' else '0-1'))
    assert summary['score'] == score and summary['result'] == result
    assert summary['reason'] == replay['reason'] and summary['failure'] is None
    assert summary['plies'] == len(replay['frames'])-1
    assert (summary['seed'], summary['color'], summary['stage']) == (
        spec['seed'], spec['color'], spec['stage'])
    assert 0 <= summary['seconds'] <= spec['wallSeconds']
    assert summary['strengthEvidence'] is strength
    if strength:
        assert not summary['linuxValidated'] and summary['evidenceHost'] == 'macOS'
    for i, group in enumerate(groups):
        assert group
        for row in group:
            assert row['error'] is None and row['virtualBytes'] == 0
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert 'timingProfile' not in row
            assert 'materialShortcircuit' not in row and 'catastropheShortcircuit' not in row
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            if i == 0:
                native = row['nativeExchange']
                assert native['enabled'] and native['errors'] == 0
                assert native['librarySha256'] == target['librarySha256']
                assert 0 <= native['timeouts'] <= native['calls']
            else:
                assert 'nativeExchange' not in row
            assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
    rebuilt = dict(passed=True, errors=[], summary=summary, startup=startup,
        decisions=[len(g) for g in groups],
        emergencies=[sum(r['source']=='emergency' for r in g) for g in groups],
        incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in groups],
        maxCurrentWorlds=[max(r['currentWorlds'] for r in g) for g in groups],
        maxKingSampleWorlds=[max((r.get('kingGuard') or {}).get('worlds', 0) for r in g) for g in groups],
        materialCompleted=[sum(k['name']=='_commit_material_check' and k['completed']
            for r in g for k in r['guards']) for g in groups],
        materialSeconds=[sum(k['seconds'] for r in g for k in r['guards']
            if k['name']=='_commit_material_check') for g in groups],
        nativeCalls=sum(r['nativeExchange']['calls'] for r in groups[0]),
        nativeTimeouts=sum(r['nativeExchange']['timeouts'] for r in groups[0]),
        catastropheCompleted=[sum(k['name']=='_catastrophe_prune' and k['completed']
            for r in g for k in r['guards']) for g in groups],
        catastropheSeconds=[sum(k['seconds'] for r in g for k in r['guards']
            if k['name']=='_catastrophe_prune') for g in groups],
        ordinaryPrivateHistory=True, rerooted=False, strengthEvidence=strength)
    if strength:
        rebuilt.update(linuxValidated=False, evidenceHost='macOS')
    assert recorded == rebuilt
    return rebuilt


def contracts(values, spec, target, strength):
    rejected = []
    for kind in ('score', 'view', 'move', 'clock', 'forfeit', 'flag', 'library',
                 'native-error', 'decision-count', 'cancelled-guard', 'guard-time', 'tree-cap'):
        replay, groups, summary, recorded = deepcopy(values)
        if kind == 'score': summary['score'] = .5 if summary['score'] != .5 else 0.
        elif kind == 'view': replay['frames'][1]['white'] = '?'*64
        elif kind == 'move': groups[0][0]['move'] = 'a1a8'
        elif kind == 'clock': groups[0][0]['budgetSeconds'] += 1.
        elif kind == 'forfeit': summary['failure'] = 'white'
        elif kind == 'flag': groups[0][0]['nativeExchange']['enabled'] = False
        elif kind == 'library': groups[0][0]['nativeExchange']['librarySha256'] = '0'*64
        elif kind == 'native-error': groups[0][0]['nativeExchange']['errors'] = 1
        elif kind == 'decision-count': recorded['decisions'][0] += 1
        elif kind == 'guard-time': recorded['materialSeconds'][0] += 1.
        elif kind == 'tree-cap': groups[0][0]['treeNodes'] = 8193
        else:
            guard = next(g for r in groups[0] for g in r['guards'])
            guard.update(completed=False, output='a1a8')
        try:
            check_game([replay, groups, summary, recorded], spec, target, strength)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corruption accepted: '+kind)
    return rejected


def review(plan):
    path = ROOT/plan['targetProtocol']; target = read(path)
    base = ROOT/target['output']; progress = read(base/'progress.json')
    state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
    assert state['status'] == progress['status'] == 'completed' and state['returncode'] == 0
    assert state['planSha256'] == sha(path) and progress['active'] is None
    assert read(base/'protocol.json') == target
    strength = bool(target['strengthEvidence'])
    if strength:
        from benchmarks.misty_native_exchange.local_screen import schedule, summarize
        specs = schedule(target); offset = 1
    else:
        specs = target['games']; offset = 0
    attempts = progress['attempts']
    labels = [f"{s['stage']}-{s['seed']}-{s['color']}" for s in specs]
    assert [a['id'] for a in attempts] == (['contracts'] if strength else [])+labels
    for i, a in enumerate(attempts):
        assert a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
        assert 0 <= a['peakRssBytes'] < 6*1024**3
        assert 0 <= a['seconds'] <= (60 if strength and i == 0 else specs[i-offset]['wallSeconds'])+2
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    runtime = read(ROOT/target['manifest'])
    for name, digest in runtime['nativeModuleHashes'].items(): assert sha(name) == digest, name
    assert sha(ROOT/target['library']) == target['librarySha256']
    for name in target['prerequisites']: assert read(ROOT/name)['passed'], name
    gate = read(base/'gate.json')
    assert gate['protocolSha256'] == sha(path) and gate['sourcePins'] == len(target['hashes'])
    totals = None
    if strength:
        totals = summarize(base, specs, attempts[1:])
        assert totals == read(base/'screen-summary.json') == gate['summary']
        assert totals['completedGames'] == 24 and not totals['partial'] and totals['cleanAudits']
        assert totals['forfeits'] == totals['technicalFailures'] == 0
        assert gate['passed'] == (totals['points'] >= 15)
        assert not gate['goalComplete'] and not gate['linuxValidated']
        assert read(base/'contracts/result.json')['passed']
        assert read(base/'candidate-identity.json') == dict(protocolSha256=sha(path),
            nativeModuleHashes=runtime['nativeModuleHashes'], sourcePins=target['hashes'],
            frozenSafetyProtocolSha256=sha(ROOT/target['safetyProtocol']),
            librarySha256=target['librarySha256'], defaultChanged=False, linuxValidated=False)
    games = []; rejected = []; aggregate = {role:Counter() for role in ('candidate','parent')}
    for i, spec in enumerate(specs):
        folder = base/labels[i]
        paths = [folder/(role+'.jsonl') for role in ('candidate','parent')]
        groups = [[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
        values = [read(folder/'replay.json'), groups, read(folder/'summary.json'), read(folder/'audit.json')]
        checked = check_game(values, spec, target, strength)
        assert read(folder/'result.json') == checked
        commands = [[runtime['pythonPath'], str(ROOT/'benchmarks/misty_native_exchange/local_wire.py'),
            '--arm', arm, *(['--exchange-library',str(ROOT/target['library'])] if j == 0 else []),
            '--bounded', '--king-guard', '--deadline-contract',
            '--seed', str(spec['seed']+1000000*j), '--stockfish', runtime['stockfish'],
            '--metrics', str(paths[j])] for j,arm in enumerate(('native','parent'))]
        assert read(folder/'commands.json') == (commands if spec['color']=='white' else commands[::-1])
        if i < 2: rejected.append(contracts(values, spec, target, strength))
        for role, rows in zip(('candidate','parent'), groups):
            for row in rows:
                count = aggregate[role]; count['decisions'] += 1
                count['source:'+row['source']] += 1
                count['optionalIncomplete'] += int(row['guardIncomplete'])
                for g in row['guards']:
                    count[g['name']+(':completed' if g['completed'] else ':expired')] += 1
                    count[g['name']+':seconds'] += g['seconds']
        games.append(dict(spec=spec, result=checked, inputHashes={p.name:sha(p) for p in [
            *paths, folder/'replay.json', folder/'commands.json', folder/'summary.json']}))
    if not strength:
        checks = dict(allGames=len(games)==8,
            largerBeliefExercised=any(g['result']['maxKingSampleWorlds'][0]>=1000
                for g in games if g['spec']['stage']=='normal'),
            materialUsedEveryGame=all(g['result']['materialCompleted'][0]>0 for g in games),
            nativeUsedEveryGame=all(g['result']['nativeCalls']>0 for g in games))
        assert gate['checks'] == checks and gate['passed'] == all(checks.values())
        assert gate['games'] == [dict(spec=g['spec'],result=g['result']) for g in games]
    return dict(passed=True, targetGatePassed=gate['passed'],
        scores={k:totals[k] for k in ('completedGames','points','wins','draws','losses')} if totals else None,
        games=games, corruptionContracts=rejected, descriptive={k:dict(v) for k,v in aggregate.items()},
        sourcePins=len(target['hashes']), newGames=0, engineProcesses=0,
        strengthEvidence=strength, linuxValidated=False, goalComplete=False, defaultChanged=False,
        limitations='Aggregate timings and completions are on different trajectories; no causal attribution.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--result-output',type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.result_output:
        save(args.result_output, review(plan)); return
    with locked_job(args.plan) as job:
        folder = job.run('full-review',[job.runtime['pythonPath'],__file__,
            '--plan',args.plan.resolve(),'--result-output',job.out/'full-review/audit.json'],plan['processSeconds'])
        result = read(folder/'audit.json'); assert result['passed']
        save(job.out/'audit.json',result)


if __name__ == '__main__':
    main()
