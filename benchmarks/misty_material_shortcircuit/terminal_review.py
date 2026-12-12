"""Independent closed-screen review; no engine invocation or new decisions."""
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
from benchmarks.misty_material_shortcircuit.local_screen import schedule, summarize


def read(path):
    return json.loads(Path(path).read_text())


def check_game(replay, groups, summary, recorded, spec):
    """Reconstruct the saved audit from raw private metrics and referee replay."""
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
        spec['seed'], spec['color'], 'screen')
    assert 0 <= summary['seconds'] <= spec['wallSeconds']
    assert summary['strengthEvidence'] and not summary['linuxValidated']
    assert summary['evidenceHost'] == 'macOS'
    for i, group in enumerate(groups):
        assert group
        for row in group:
            assert row['error'] is None and row['virtualBytes'] == 0
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert 'timingProfile' not in row
            assert not row.get('catastropheShortcircuit', {}).get('enabled', False)
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            if i == 0:
                assert row['materialShortcircuit']['enabled'] is True
            else:
                assert 'materialShortcircuit' not in row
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
        ordinaryPrivateHistory=True, rerooted=False, strengthEvidence=True,
        linuxValidated=False, evidenceHost='macOS')
    assert recorded == rebuilt
    return rebuilt


def contracts(values, spec):
    check_game(*values, spec)
    rejected = []
    for kind in ('score', 'view', 'move', 'clock', 'forfeit', 'flag',
                 'decision-count', 'cancelled-guard', 'material-time', 'tree-cap'):
        replay, groups, summary, recorded = deepcopy(values)
        if kind == 'score': summary['score'] = .5 if summary['score'] != .5 else 0.
        elif kind == 'view': replay['frames'][1]['white'] = '?'*64
        elif kind == 'move': groups[0][0]['move'] = 'a1a8'
        elif kind == 'clock': groups[0][0]['budgetSeconds'] += 1.
        elif kind == 'forfeit': summary['failure'] = 'white'
        elif kind == 'flag': groups[0][0]['materialShortcircuit']['enabled'] = False
        elif kind == 'decision-count': recorded['decisions'][0] += 1
        elif kind == 'material-time': recorded['materialSeconds'][0] += 1.
        elif kind == 'tree-cap': groups[0][0]['treeNodes'] = 8193
        else:
            guard = next(g for r in groups[0] for g in r['guards'])
            guard.update(completed=False, output='a1a8')
        try:
            check_game(replay, groups, summary, recorded, spec)
        except (AssertionError, ValueError, KeyError, TypeError):
            rejected.append(kind)
        else:
            raise AssertionError('Corruption accepted: '+kind)
    return rejected


def review(plan):
    target_path = ROOT/plan['targetProtocol']; target = read(target_path)
    base = ROOT/target['output']; progress = read(base/'progress.json')
    assert progress['status'] == 'completed' and progress['active'] is None
    assert read(base/'protocol.json') == target
    specs = schedule(target); attempts = progress['attempts']
    assert [a['id'] for a in attempts] == ['contracts']+[
        f"screen-{s['seed']}-{s['color']}" for s in specs]
    for i, a in enumerate(attempts):
        assert a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
        assert 0 <= a['peakRssBytes'] < 6*1024**3
        assert 0 <= a['seconds'] <= (60 if i == 0 else specs[i-1]['wallSeconds'])+2
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    runtime = read(ROOT/target['manifest'])
    for name, digest in runtime['nativeModuleHashes'].items():
        assert sha(name) == digest, name
    for path in target['prerequisites']:
        assert read(ROOT/path)['passed'], path
    identity = read(base/'candidate-identity.json')
    assert identity == dict(protocolSha256=sha(target_path),
        nativeModuleHashes=runtime['nativeModuleHashes'], sourcePins=target['hashes'],
        frozenSafetyProtocolSha256=sha(ROOT/target['safetyProtocol']),
        defaultChanged=False, linuxValidated=False)
    assert read(base/'contracts/result.json')['passed']
    totals = summarize(base, specs, attempts[1:])
    assert totals == read(base/'screen-summary.json')
    assert totals['completedGames'] == 24 and not totals['partial'] and totals['cleanAudits']
    assert totals['forfeits'] == totals['technicalFailures'] == 0
    gate = read(base/'gate.json')
    assert gate['summary'] == totals and gate['passed'] == (totals['points'] >= 15)
    assert gate['protocolSha256'] == sha(target_path) and gate['sourcePins'] == len(target['hashes'])
    assert not gate['goalComplete'] and not gate['linuxValidated']
    result = []; rejected = []; aggregates = {r:Counter() for r in ('candidate', 'parent')}
    for i, spec in enumerate(specs):
        folder = base/f"screen-{spec['seed']}-{spec['color']}"
        paths = [folder/(r+'.jsonl') for r in ('candidate', 'parent')]
        groups = [[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
        values = [read(folder/'replay.json'), groups, read(folder/'summary.json'), read(folder/'audit.json')]
        checked = check_game(*values, spec)
        assert read(folder/'result.json') == checked
        commands = [[runtime['pythonPath'], str(ROOT/'benchmarks/misty_material_shortcircuit/local_wire.py'),
            '--arm', arm, '--bounded', '--king-guard', '--deadline-contract',
            '--seed', str(spec['seed']+1000000*j), '--stockfish', runtime['stockfish'],
            '--metrics', str(paths[j])] for j, arm in enumerate(('shortcut', 'parent'))]
        assert read(folder/'commands.json') == (commands if spec['color']=='white' else commands[::-1])
        if i < 2:
            rejected.append(dict(seed=spec['seed'], color=spec['color'], rejected=contracts(values, spec)))
        for role, rows in zip(('candidate', 'parent'), groups):
            for row in rows:
                counts = aggregates[role]; counts['decisions'] += 1
                counts['source:'+row['source']] += 1
                counts['empty'] += int(row['currentWorlds'] == 0)
                counts['optionalIncomplete'] += int(row['guardIncomplete'])
                for g in row['guards']:
                    counts[g['name']+(':completed' if g['completed'] else ':expired')] += 1
                    counts[g['name']+':seconds'] += g['seconds']
        last = groups[0][-1]; king = last.get('kingGuard') or {}
        result.append(dict(summary=values[2], audit=checked, finalSource=last['source'],
            finalKingRisk=king.get('counts', {}).get(last['move']),
            finalGuards=last['guards'], inputHashes={p.name:sha(p) for p in [
                *paths, folder/'replay.json', folder/'commands.json', folder/'summary.json']}))
    return dict(passed=True, advanced=totals['passed'],
        scores={k:totals[k] for k in ('completedGames', 'points', 'wins', 'draws', 'losses', 'forfeits', 'technicalFailures')},
        games=result, descriptive={k:dict(v) for k,v in aggregates.items()},
        corruptionContracts=rejected, sourcePins=len(target['hashes']),
        limitations='Aggregate guard totals come from different game trajectories; not causal attribution.',
        newGames=0, engineProcesses=0, evidenceHost='macOS', linuxValidated=False,
        goalComplete=False, defaultChanged=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--result-output', type=Path); args = p.parse_args(); plan = read(args.plan)
    if args.result_output:
        save(args.result_output, review(plan)); return
    with locked_job(args.plan) as job:
        folder = job.run('full-review', [job.runtime['pythonPath'], __file__,
            '--plan', args.plan.resolve(), '--result-output', job.out/'full-review/audit.json'],
            plan['processSeconds'])
        result = read(folder/'audit.json'); assert result['passed']
        save(job.out/'audit.json', result)


if __name__ == '__main__':
    main()
