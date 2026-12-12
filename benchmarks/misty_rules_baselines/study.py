"""Frozen Mac parent versus explicit weak controls, with arena-style turn isolation.

The two opponents are local, public observation-only policies. Neither is
represented as a reconstruction of an unknown arena team's implementation.
"""
import argparse
from collections import Counter
from contextlib import nullcontext
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def specs(plan, startup=False):
    rows = []
    for index, opponent in enumerate(plan['opponents']):
        first = plan['startupSeeds'][index] if startup else plan['gameSeeds'][index]
        pairs = 1 if startup else plan['pairsPerOpponent']
        for pair in range(pairs):
            for color in (('white','black') if pair % 2 == 0 else ('black','white')):
                rows.append(dict(opponent=opponent, color=color, seed=first+pair,
                    stage='startup' if startup else 'games', base=180, increment=2,
                    maxPlies=4 if startup else 1000))
    return rows


def parity(plan, seed, enabled, out):
    sys.path[:0] = [str(ROOT/plan['native']), str(ROOT/plan['parentSource']/'src')]
    from benchmarks.misty_resolve_throughout import configuration
    from benchmarks.misty_idle_budget import policy
    from benchmarks.misty_rules_baselines.telemetry import observed_controller
    from benchmarks.misty_catastrophe_shortcircuit.integration import decision
    old_configure = configuration.configure

    def configure(sf, enabled=False):
        value = old_configure(sf, enabled=enabled)
        os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_INFORMATION_COST='0')
        return value

    parent = policy.Controller
    with patch.object(configuration, 'configure', configure), (
            patch.object(policy, 'Controller', observed_controller(parent)) if enabled else nullcontext()):
        result = decision(plan, 'parent', seed, None, out)
    result['observed'] = enabled
    return result


def commands(plan, spec, out, plan_path):
    runtime = read(ROOT/plan['manifest'])
    candidate = [runtime['pythonPath'], str(ROOT/'benchmarks/misty_rules_baselines/local_wire.py'),
        '--arm','parent','--cost-plan',str(plan_path.resolve()),
        '--identity-output',str(out/'identity.json'), '--bounded','--king-guard','--deadline-contract',
        '--seed',str(spec['seed']), '--stockfish',runtime['stockfish'], '--metrics',str(out/'candidate.jsonl')]
    opponent = [runtime['pythonPath'], '-u', str(ROOT/plan['opponents'][spec['opponent']]),
                '--seed', str(spec['seed']+1000000)]
    return [candidate,opponent] if spec['color'] == 'white' else [opponent,candidate]


def audit(plan, spec, replay, rows, isolation):
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    from benchmarks.misty_soft_selection.startup_contract import audit_startup
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_time_allocation.audit import expected_budget
    from benchmarks.misty_information_cost.wire_audit_v2 import cost_row
    assert not replay.get('failedSide') and replay['result'] != '*'
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl'] == dict(baseSeconds=180, incrementSeconds=2)
    replay_truth(replay, spec); startup = audit_startup(replay)
    side = spec['color']; first = 0 if side == 'white' else 1
    frames = replay['frames']; wire = {}
    for event in replay['protocol']['events']:
        if event['direction'] != 'input': continue
        text = event['text']
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert text == frames[event['ply']][event['side']]
            continue
        try: clock = float(text)
        except ValueError: continue
        assert math.isfinite(clock) and clock > 0
        key = event['side'], event['ply']; assert key not in wire
        wire[key] = clock
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        actor = ply % 2
        assert min(after['clocks']) > 0
        assert abs(before['clocks'][1-actor]-after['clocks'][1-actor]) < 1e-6
        assert before['clocks'][actor]+2-after['clocks'][actor] >= -2e-6
    plies = list(range(first,len(frames)-1,2)); assert len(rows) == len(plies)
    stop_reasons = Counter(); sources = Counter(); clocks = []; cpus = []; iters = []; nodes = []
    for ply,row in zip(plies,rows):
        before,after = frames[ply],frames[ply+1]
        assert row['ply'] == ply and row['move'] == after['move']
        charged = before['clocks'][first]+2-after['clocks'][first]
        assert row['decisionSeconds'] <= charged+.002
        assert abs(row['inputClockSeconds']-wire[side,ply]) < 2e-6
        assert abs(row['budgetSeconds']-expected_budget(wire[side,ply],2,None)) < 1e-9
        assert 0 <= row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['error'] is None and row['virtualBytes'] == 0
        assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert row['snapshot']['endpoint'] == row['endpoint'] == ply
        assert row['snapshot']['digest'] == row['digest']
        audit_decision(row,before[side],side); audit_idle(row)
        cost_row(row,before[side],side,False)
        perf = row['performanceDiagnostic']
        assert not perf['policyChanged'] and perf['selfCpuSeconds'] >= 0
        assert perf['observerWallSeconds'] >= row['decisionSeconds']
        for event in perf['stopEvents']:
            assert event['phase'] in ('search','commit',None)
            stop_reasons[event['phase'] or 'outside-turn',event['reason']] += 1
        sources[row['source']] += 1; clocks.append(row['decisionSeconds'])
        cpus.append(perf['selfCpuSeconds']); iters.append(row['iterations']); nodes.append(row['treeNodes'])
    for color in ('white','black'):
        freezes = [e for e in isolation if e['side'] == color and e['operation'] == 'freeze']
        assert len(freezes) == 1+len(range(0 if color == 'white' else 1,len(frames)-1,2))
        assert all(e['processes'] and all('T' in p['state'] or 'Z' in p['state'] for p in e['processes']) for e in freezes)
        assert all(e['sampledRssBytes'] < 4*1024**3 for e in freezes)
    own_freezes = [e for e in isolation if e['side'] == side and e['operation'] == 'freeze']
    return dict(passed=True, startup=startup, decisions=len(rows), sources=dict(sources),
        stopReasons=[dict(phase=k[0],reason=k[1],count=v) for k,v in sorted(stop_reasons.items())],
        medianTurnSeconds=statistics.median(clocks), medianIterations=statistics.median(iters),
        medianTreeNodes=statistics.median(nodes), candidateSelfCpuSeconds=sum(cpus),
        candidateGroupCpuSeconds=own_freezes[-1]['totalCpuSeconds']-own_freezes[0]['totalCpuSeconds'],
        sampledPeakGroupRssBytes=max(e['sampledRssBytes'] for e in own_freezes),
        cpuLimitation='Group CPU is sampled by ps at stopped turn boundaries; not an arena quota or gVisor reproduction.',
        turnIsolationVerified=True, newPolicy=False)


def match(plan, spec, out, plan_path):
    import referee
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    ordered = commands(plan,spec,out,plan_path); save(out/'commands.json',ordered)
    isolation = []; start = time.monotonic()
    names = ['Combined EP parent (Mac)',spec['opponent']]
    if spec['color'] == 'black': names.reverse()
    try:
        with patch.object(referee,'Bot',isolated_bot(referee.Bot,isolation)):
            replay = referee.run_match(*ordered,base=180,increment=2,max_plies=spec['maxPlies'],
                white_name=names[0],black_name=names[1])
    finally:
        save(out/'turn-isolation.json',isolation)
    save(out/'replay.json',replay)
    result = replay['result']; score = None if result == '*' else .5 if result == '1/2-1/2' else float(
        result == ('1-0' if spec['color'] == 'white' else '0-1'))
    summary = dict(**spec,result=result,score=score,reason=replay['reason'],
        failure=replay.get('failedSide'),plies=len(replay['frames'])-1,seconds=time.monotonic()-start,
        evidenceHost='macOS',strengthPilot=spec['stage']=='games',goalAchieved=False)
    save(out/'summary.json',summary)
    try:
        rows = [json.loads(s) for s in (out/'candidate.jsonl').read_text().splitlines()]
        result = audit(plan,spec,replay,rows,isolation)
        identity = read(out/'identity.json')
        assert identity['arm'] == 'parent' and not identity['costEnabled']
        assert identity['runtimeFlags'] == dict(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1',FOW_INFORMATION_COST='0')
        assert identity['privateCastling']
        for name,digest in identity['hashes'].items(): assert sha(ROOT/name) == plan['hashes'][name] == digest
        result['summary'] = summary
    except BaseException as error:
        save(out/'audit.json',dict(passed=False,error=repr(error),summary=summary)); raise
    save(out/'audit.json',result)
    return result


def ledger(job):
    closed = [read(p) for p in job.out.glob('*/summary.json')]
    scores = {}
    for opponent in job.plan['opponents']:
        games = [g for g in closed if g['opponent']==opponent and g['stage']=='games']
        scores[opponent] = dict(games=len(games),points=sum(g['score'] or 0 for g in games),
            wins=sum(g['score']==1 for g in games),draws=sum(g['score']==.5 for g in games),
            losses=sum(g['score']==0 for g in games),failures=sum(bool(g['failure']) or g['score'] is None for g in games))
    save(job.out/'closed-games.json',closed)
    job.record(scores=scores, failedAttempts=[a['id'] for a in job.state['attempts'] if a['status']=='failed'])
    return scores


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--mode',choices=('contracts','parity','startup','games'))
    parser.add_argument('--seed',type=int); parser.add_argument('--observed',action='store_true')
    parser.add_argument('--index',type=int); parser.add_argument('--output',type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.mode == 'contracts':
        from benchmarks.misty_rules_baselines import telemetry,turn_isolation
        save(args.output/'result.json',dict(passed=True,telemetry=telemetry.contracts(),isolation=turn_isolation.contracts()))
        return
    if args.mode == 'parity':
        save(args.output/'result.json',parity(plan,args.seed,args.observed,args.output)); return
    if args.index is not None:
        spec = specs(plan,args.mode=='startup')[args.index]
        save(args.output/'result.json',match(plan,spec,args.output,args.plan)); return
    with locked_job(args.plan) as job:
        assert read(ROOT/plan['safetyReview'])['currentSourceRuntimeQualified']
        job.env['PYTHONPATH'] = str(ROOT/'vendor/mit-starter')
        def run(label,mode,*options,timeout=60):
            folder = job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--mode',mode,'--output',folder,*options],timeout)
            return read(folder/'result.json')
        run('contracts','contracts')
        job.run('random-baseline-contracts',[job.runtime['pythonPath'],'-m','unittest',
                'test_uniform_random'],180,cwd=ROOT/'vendor/mit-starter')
        for seed in plan['paritySeeds']:
            control = run(f'parity-{seed}-control','parity','--seed',seed)
            observer = run(f'parity-{seed}-observed','parity','--seed',seed,'--observed')
            assert control['fingerprint'] == observer['fingerprint'] and control['before'] == observer['before']
        save(job.out/'telemetry-gate.json',dict(passed=True,paritySeeds=plan['paritySeeds'],newPolicy=False))
        for startup in (True,False):
            for index,spec in enumerate(specs(plan,startup)):
                label = f"{spec['stage']}-{spec['opponent']}-{spec['seed']}-{spec['color']}"
                job.record(activeGame=spec)
                try:
                    run(label,spec['stage'],'--index',index,timeout=180 if startup else 3000)
                finally: scores = ledger(job)
                job.record(activeGame=None)
                print(json.dumps(scores),flush=True)
            if startup: save(job.out/'startup-gate.json',dict(passed=True,games=4,turnIsolation=True))
        assert all(s['games']==8 and s['failures']==0 for s in scores.values())
        save(job.out/'result.json',dict(completed=True,scores=scores,goalAchieved=False,
            defaultChanged=False,arenaEquivalent=False,
            interpretation='Weak-control local pilot only. Scores and traces inform CPU-stress and Linux follow-up; no promotion.'))


if __name__ == '__main__': main()
