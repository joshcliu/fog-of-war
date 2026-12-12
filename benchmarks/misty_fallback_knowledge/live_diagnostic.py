"""Four preregistered normal-clock Mac games; no Linux strength selection."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def play(plan, arm, color, seed, stockfish, out):
    from referee import run_match
    from run_depth_eval import audit_pair
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_fallback_knowledge.audit import audit_knowledge
    from benchmarks.misty_bridge.adapter import PrivateHistory
    spec = plan['game']; stem = f'{seed}-{color}'
    metrics = [out/(stem+s) for s in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    names = [arm, 'parent']; sides = [color, 'black' if color == 'white' else 'white']
    commands = [[sys.executable, str(ROOT/'benchmarks/misty_fallback_knowledge/wire_probe_adapter.py'),
                 '--entrypoint', name, *plan['bots'][name]['flags'], '--seed', str(seed+i*1000000),
                 '--stockfish', stockfish, '--metrics', str(metrics[i])]
                for i, name in enumerate(names)]
    ordered = commands if color == 'white' else commands[::-1]
    labels = [plan['bots'][n]['label'] for n in names]
    labels = labels if color == 'white' else labels[::-1]
    save(out/'commands.json', ordered)
    started = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'],
                       white_name=labels[0], black_name=labels[1])
    save(out/(stem+'.json'), replay)
    rows = [[json.loads(line) for line in p.read_text().splitlines()] if p.exists() else [] for p in metrics]
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if color == 'white' else '0-1'))
    game = dict(arm=arm, color=color, seed=seed, score=score, result=result, reason=replay['reason'],
                failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
                seconds=time.monotonic()-started, metrics=rows[0], replay=stem+'.json',
                strengthEvidence=False, platform='macOS diagnostic')
    save(out/'summary.json', dict(games=[game]))
    audit = dict(passed=False, protocolErrors=[], clockAnomalies=[],
                 privateEmergencyUses=0, shieldOverrides=0, captorOverrides=0,
                 candidateIdleRecoveries=0, parentIdleRecoveries=0,
                 rawMetricsPreserved=True, virtualMemoryValidated=False,
                 rssPolicy='Outer process-tree watchdog, 6 GiB', strengthEvidence=False)
    try:
        audit.update(audit_pair(out, spec['increment'], 1))
        assert result != '*' and not game['failure'], replay['reason']
        for side, group in zip(sides, rows):
            assert len(group) == len(range(0 if side == 'white' else 1, game['plies'], 2)), 'Missing accepted move metrics'
        # Mac virtual-address accounting is not Linux /proc telemetry. Preserve
        # raw metrics; waive only that field in the shared Linux audit copy.
        portable = deepcopy(rows)
        for group in portable:
            for row in group: row['virtualBytes'] = 0
        audit['startup'] = audit_protocol(replay, dict(zip(sides, portable)),
                                          {s: 'bounded-misty' for s in sides}, spec)
        history = PrivateHistory(color == 'white'); seen = -1; recent = []
        for row in rows[0]:
            while seen < row['ply']:
                seen += 1; history.accept(replay['frames'][seen][color])
            extra = audit_knowledge(row, history, plan['bots'][arm]['flags'], recent)
            audit['privateEmergencyUses'] += extra['emergencyUsed']
            audit['shieldOverrides'] += extra['shieldOverrides']
            audit['captorOverrides'] += extra['captorOverrides']
            audit['candidateIdleRecoveries'] += audit_idle(row)[1]
            recent = (recent+[row['move']])[-12:]
        for row in rows[1]: audit['parentIdleRecoveries'] += audit_idle(row)[1]
        assert not audit['clockAnomalies'], 'Clock anomaly'
        audit['passed'] = True
    except (AssertionError, ValueError, KeyError, TypeError) as error:
        audit['protocolErrors'].append(repr(error))
    audit['candidateEmergencyDecisions'] = sum(r['source'] == 'emergency' for r in rows[0])
    audit['parentEmergencyDecisions'] = sum(r['source'] == 'emergency' for r in rows[1])
    save(out/'audit.json', audit)
    compact = {k: v for k, v in game.items() if k != 'metrics'}
    print(json.dumps(dict(game=compact, audit=audit)), flush=True)
    if not audit['passed']: raise SystemExit('Preserved failed diagnostic game; stop for review')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--play', action='store_true'); p.add_argument('--arm'); p.add_argument('--color')
    p.add_argument('--seed', type=int); p.add_argument('--stockfish'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    assert sys.platform == 'darwin'
    if a.play:
        assert (a.arm, a.color, a.seed) in {(g['arm'], g['color'], g['seed']) for g in plan['games']}
        play(plan, a.arm, a.color, a.seed, a.stockfish, a.output); return
    with locked_job(a.plan) as job:
        assert len(plan['games']) == 4
        assert {(g['arm'], g['color']) for g in plan['games']} == {
            (arm, color) for arm in ('shield', 'captor') for color in ('white', 'black')}
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        save(job.out/'host.json', dict(platform=platform.platform(), cpuCount=os.cpu_count(),
             loadAverage=os.getloadavg(), pid=os.getpid(), linuxComparable=False))
        results = []
        for game in plan['games']:
            folder = job.run(game['id'], [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                '--play', '--arm', game['arm'], '--color', game['color'], '--seed', game['seed'],
                '--stockfish', job.runtime['stockfish'], '--output', job.out/game['id']], game['timeoutSeconds'])
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1])
            assert result['audit']['passed']; results.append(result)
            save(job.out/'completed-games.json', dict(games=results, plannedGames=4, strengthEvidence=False))
        save(job.out/'gate.json', dict(passed=True, games=results, strengthEvidence=False,
             linuxValidated=False, selectionAuthorized=False,
             note='Completed normal-clock engineering diagnostic. No pooling with Linux scores or candidate selection.'))


if __name__ == '__main__': main()
