"""Validate the complete schedule, outcome gates and private post-game audit."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def checks(plan):
    from benchmarks.misty_fallback_knowledge.study import schedule, summarize, select
    from benchmarks.misty_fallback_knowledge.audit import audit_knowledge
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_bridge.adapter import PrivateHistory
    schedules = [schedule(plan, s) for s in plan['stageOrder']]
    assert list(map(len, schedules)) == [8, 8, 48]
    games = [g for rows in schedules for g in rows]
    assert len(games) == len(set(games)) == 64
    assert len({seed for _, seed, _ in games}) == 32
    for stage in plan['stageOrder']:
        for arm in plan['arms']:
            rows = [r for r in schedule(plan, stage) if r[0] == arm]
            assert len(rows) == plan[stage]['gamesPerArm']
            assert sum(r[2] == 'white' for r in rows) == len(rows)//2
    sample = [dict(opponent='parent', seed=i, color=color, score=float(i < 8), failure=None)
              for i in range(12) for color in ('black', 'white')]
    audits = [dict(passed=True) for _ in sample]; attempts = [dict(returncode=0) for _ in sample]
    good = summarize(sample, audits, attempts, 24)
    assert good['screenPassed'] and not good['goalScoreReached']
    for side in ('black', 'white'):
        bad = deepcopy(sample); bad[0]['failure'] = side
        assert not summarize(bad, audits, attempts, 24)['screenPassed']
    assert not summarize(sample[:-1], audits[:-1], attempts[:-1], 24)['screenPassed']
    assert not summarize(sample, audits, attempts+[dict(returncode=1)], 24)['screenPassed']
    bad = deepcopy(audits); bad[0]['passed'] = False
    assert not summarize(sample, bad, attempts, 24)['screenPassed']
    try: summarize(sample+[sample[0]], audits, attempts, 24)
    except ValueError: pass
    else: raise AssertionError('Duplicate score accepted')
    totals = {n: deepcopy(good) for n in plan['selectionOrder']}
    assert select(totals, plan['selectionOrder']) == 'shield'
    totals['captor']['points'] = 18
    assert select(totals, plan['selectionOrder']) == 'captor'
    totals['shield']['partial'] = True
    assert select(totals, plan['selectionOrder']) is None

    count = corruptions = 0
    parent = ROOT/'results/macos-misty-hidden-captor-integration-2026-11-03-v1'
    for path in sorted(parent.glob('rollout-*/continuation.json')):
        trace = json.loads(path.read_text()); case = trace['case']
        wire, own = private_fixture(ROOT/case['replay'], case['color'])
        history = PrivateHistory(case['color'] == 'white')
        for ply in range(case['ply']+1): history.accept(wire[ply])
        recent = [own[p] for p in sorted(own) if p < case['ply']][-12:]
        cursor = 0; flags = plan['bots']['captor' if trace['arm'] == 'on' else 'shield']['flags']
        for row in trace['decisions']:
            while history.ply < row['ply']:
                history.accept(trace['frames'][cursor][case['color']]); cursor += 1
            assert history.current == row['private']
            audit_knowledge(row, history, flags, recent); count += 1
            bad = deepcopy(row); bad['move'] = 'a1a1'
            try: audit_knowledge(bad, history, flags, recent)
            except AssertionError: corruptions += 1
            else: raise AssertionError('Illegal output accepted')
            captor = row['privateEmergency'].get('hiddenCaptor')
            if captor and captor['fact'] is not None:
                bad = deepcopy(row); bad['privateEmergency']['hiddenCaptor']['fact']['squareName'] = 'stale'
                try: audit_knowledge(bad, history, flags, recent)
                except AssertionError: corruptions += 1
                else: raise AssertionError('Corrupted capture fact accepted')
            recent = (recent+[row['move']])[-12:]
    assert count == 60 and corruptions > 60
    return dict(passed=True, scheduledGames=64, scheduledStrengthGames=48, balanced=True,
                completeScreenSelection=True, bothSideFailuresRejected=True,
                auditedRealEmergencyDecisions=count, rejectedCorruptions=corruptions,
                strengthEvidence=False)


def wire(plan, arm, color, seed, stockfish, out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_fallback_knowledge.audit import audit_knowledge
    from benchmarks.misty_bridge.adapter import PrivateHistory
    metrics = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = [[sys.executable, str(ROOT/'benchmarks/misty_fallback_knowledge/wire_probe_adapter.py'),
                 '--entrypoint', name, *plan['bots'][name]['flags'], '--seed', str(seed+i*1000000),
                 '--stockfish', stockfish, '--metrics', str(metrics[i])]
                for i, name in enumerate((arm, 'parent'))]
    ordered = commands if color == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=20., increment=.2, max_plies=12)
    save(out/'replay.json', replay)
    assert replay['result'] != '*' and not replay.get('failedSide'), replay['reason']
    rows = [[json.loads(line) for line in p.read_text().splitlines()] for p in metrics]
    portable = deepcopy(rows)
    for group in portable:
        for row in group: row['virtualBytes'] = 0
    sides = [color, 'black' if color == 'white' else 'white']
    startup = audit_protocol(replay, dict(zip(sides, portable)),
                             {s: 'bounded-misty' for s in sides}, dict(base=20., increment=.2))
    history = PrivateHistory(color == 'white'); seen = -1; recent = []
    for row in rows[0]:
        while seen < row['ply']:
            seen += 1; history.accept(replay['frames'][seen][color])
        audit_knowledge(row, history, plan['bots'][arm]['flags'], recent); audit_idle(row)
        recent = (recent+[row['move']])[-12:]
    for row in rows[1]: audit_idle(row)
    return dict(passed=True, arm=arm, color=color, seed=seed, decisions=sum(map(len, rows)),
                startup=startup, rawMetricsPreserved=True, virtualMemoryValidated=False,
                strengthEvidence=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', required=True, type=Path)
    p.add_argument('--mode', choices=('checks', 'wire')); p.add_argument('--arm'); p.add_argument('--color')
    p.add_argument('--seed', type=int); p.add_argument('--stockfish'); p.add_argument('--output', type=Path)
    a = p.parse_args(); spec = json.loads(a.plan.read_text()); cohort = json.loads((ROOT/spec['cohortProtocol']).read_text())
    if a.mode:
        result = checks(cohort) if a.mode == 'checks' else wire(cohort, a.arm, a.color, a.seed, a.stockfish, a.output)
        print(json.dumps(result), flush=True); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        results = {}
        for attempt in spec['attempts']:
            command = [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), *attempt['args'],
                       '--stockfish', job.runtime['stockfish'], '--output', job.out/attempt['id']]
            folder = job.run(attempt['id'], command, attempt['timeoutSeconds'])
            result = json.loads((folder/'stdout.txt').read_text().splitlines()[-1]); assert result['passed']
            results[attempt['id']] = result
        assert len(results) == 5
        assert {(r['arm'], r['color']) for n, r in results.items() if n != 'checks'} == {
            (arm, color) for arm in ('shield', 'captor') for color in ('black', 'white')}
        save(job.out/'gate.json', dict(passed=True, processes=5, wireGames=4,
            wireDecisions=sum(r['decisions'] for n, r in results.items() if n != 'checks'),
            checks=results['checks'], cohortSha256=sha(ROOT/spec['cohortProtocol']),
            protocolSha256=sha(a.plan), strengthEvidence=False, linuxValidated=False))


if __name__ == '__main__': main()
