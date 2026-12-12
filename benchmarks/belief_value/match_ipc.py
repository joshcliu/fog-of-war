"""Fresh frozen-policy corpus game; telemetry is part of the charged turn."""
import argparse
import json
from pathlib import Path
import resource
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.continuation_value.study_v3 import save
from benchmarks.belief_value.ipc import Recorder


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('smoke', 'parents'), required=True)
    p.add_argument('--index', type=int, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text()); spec = plan[a.stage][a.index]; out = a.output
    resource.setrlimit(resource.RLIMIT_AS, (6*1024**3, 6*1024**3))
    from benchmarks.misty_thp.launch import state
    assert state() == 1, 'Worker THP policy was not inherited'
    save(out/'process-policy.json', dict(thpDisabled=True, state=state()))
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    import referee
    from benchmarks.belief_value.audit import game, check_hashes
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.continual_search.startup_admission import limited_bot
    kinds = dict(white='v5' if spec['white'] else spec['opponent'],
                 black=spec['opponent'] if spec['white'] else 'v5')
    commands = []; names = []; recorders = {}; drain_errors = []
    for index, side in enumerate(('white', 'black')):
        kind = kinds[side]
        seed = spec['seed']+(1000000 if ((side == 'white') != spec['white']) else 0)
        metrics = out/(side+'-metrics.jsonl')
        if kind == 'v5':
            recorders[side] = Recorder(out/(side+'-belief.jsonl'))
            cmd = [str(ROOT/plan['python']), '-I', '-S', '-B', str(ROOT/'benchmarks/belief_value/launch_ipc.py'),
                   '--payload', str(ROOT/plan['payload']), '--seed', str(seed), '--metrics', str(metrics),
                   '--private-socket', str(recorders[side].address)]
        else:
            bot = plan['bots'][kind]
            cmd = [str(ROOT/bot['root']/'reference/assets/obscuro'), *bot['flags'],
                   '--seed', str(seed), '--metrics', str(metrics)]
        commands.append(cmd); names.append(kind)
    save(out/'commands.json', commands); save(out/'spec.json', spec)
    events = []; started = time.monotonic()
    bot = limited_bot(isolated_bot(referee.Bot, events), ROOT/plan['output']/'startup-slots',
                      2, out/'startup-admission.jsonl', 300.)
    try:
        with patch.object(referee, 'Bot', bot):
            replay = referee.run_match(*commands, base=180., increment=2., match_id=spec['id'],
                white_name=names[0], black_name=names[1],
                max_plies=plan['smokeMaxPlies'] if a.stage == 'smoke' else plan['maximumAbsolutePly'])
    finally:
        save(out/'isolation.json', events)
        drains = {}
        for side,recorder in recorders.items():
            try:drains[side] = recorder.finish()
            except BaseException as error:
                drains[side] = dict(complete=False,error=repr(error));drain_errors.append(side)
        save(out/'ipc-drains.json',drains)
    save(out/'replay.json', replay)
    censored = replay['reason'] == 'Move limit reached'
    summary = dict(**spec, stage=a.stage, result=replay['result'], reason=replay['reason'],
                   failedSide=replay.get('failedSide'), censored=censored, plies=len(replay['frames'])-1,
                   seconds=time.monotonic()-started, strengthEvidence=False)
    save(out/'summary.json', summary)
    try:
        assert not drain_errors, 'Private recorder drain failed: '+str(drain_errors)
        assert not replay.get('failedSide') and replay['result'] != '*', 'Recorded game/startup failure'
        metrics = {side: [json.loads(s) for s in (out/(side+'-metrics.jsonl')).read_text().splitlines()]
                   for side in ('white', 'black')}
        private = {side: check_hashes(out/(side+'-belief.jsonl'), metrics[side])
                   for side in kinds if kinds[side] == 'v5'}
        audit = game(replay, metrics, private, kinds, plan, smoke=a.stage == 'smoke')
        frozen = [e for e in events if e['operation'] == 'freeze']
        assert frozen and all(e['sampledRssBytes'] < 6*1024**3 for e in frozen)
        assert all(all('T' in q['state'] or 'Z' in q['state'] for q in e['processes']) for e in frozen)
        audit.update(turnIsolation=True, maximumBotRssBytes=max(e['sampledRssBytes'] for e in frozen))
        save(out/'audit.json', audit)
    except BaseException as exc:
        save(out/'audit-failure.json', dict(error=repr(exc))); raise
    print(json.dumps(summary), flush=True)


if __name__ == '__main__': main()
