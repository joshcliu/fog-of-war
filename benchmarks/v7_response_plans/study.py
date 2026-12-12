"""Seal a private plan, then score its first decision with matched v7 continuations."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import statistics
import sys
import time

from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_shadow_reply.study import private_inputs, frames
from benchmarks.v7_response_plans.build import build
from benchmarks.v7_response_plans.planner import History, PrivateQueries, choose


def history(data, seat, ply):
    views, actions = private_inputs(data,seat,ply)
    banks = tuple(data[j]['clocks'][int(seat=='black')] for j in range(int(seat=='black'),ply+1,2))
    return History(seat,tuple(views),tuple(actions)),banks


def fork(p, spec, data, selection, dest):
    moves = sorted({selection[k] for k in ('native','target','solver')})
    if len(moves) <= 1:
        return {}
    random.Random(spec['seed']).shuffle(moves)
    observations = []
    outcomes = {}
    ply = spec['ply']
    for move in moves:
        case = dict(side=spec['seat'], ply=ply, prefix=data[:ply+1], futureSeeds=[spec['seed']],
                    native=move, expert=move, postDecisionClocks=data[ply+1]['clocks'])
        with ExitStack() as scope:
            game, seats, trace = forks.replay_private_prefix(dict(stockfish=p['engine']),case,ROOT/p['brain'],4,scope)
            assert trace[-1]['choice'] == selection['native']
            if observations:
                assert observations == trace
            else:
                observations = trace
                write(dest/'frozen-prefix.json',trace)
            outcome = forks.live.commit(game, {'move':move})
            assert game.frames[-1]['clocks'] == case['postDecisionClocks']
            outcome = outcome or forks.live.play(game,seats)
            assert outcome is not None
            forks.live.log_game(dest,move,game,outcome)
            if outcome['failedSide'] is not None:
                raise RuntimeError('forfeit in terminal continuation: '+str(outcome))
            forks.audit_frames(dict(frames=game.frames,**outcome),800)
            outcomes[move] = outcome['result']
    return outcomes


def summarize(rows, seed):
    pairs = defaultdict(list)
    conditional = {k:Counter() for k in ('native','solver','target')}
    for r in rows:
        scores = dict.fromkeys(conditional,0.)
        if r['outcomes']:
            for arm in scores:
                result = r['outcomes'][r['selection'][arm]]
                points = .5 if result=='1/2-1/2' else int((result=='1-0') == (r['seat']=='white'))
                scores[arm] = points
                conditional[arm][{0:'loss',.5:'draw',1:'win'}[points]] += 1
                conditional[arm]['points'] += points
        pairs[r['family']].append(scores)
    assert all(len(group)==2 for group in pairs.values())
    diffs = {}
    for control in ('native','solver'):
        values = [statistics.mean(s['target']-s[control] for s in group) for group in pairs.values()]
        rng = random.Random(seed)
        boot = sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(5000))
        diffs[control] = dict(allOriginGain=statistics.mean(values), paired95=[boot[124],boot[4874]])
    disagreements = sum(r['selection']['solver']!=r['selection']['target'] for r in rows)
    return dict(starts=len(rows), pairedFamilies=len(pairs), closedTails=sum(len(r['outcomes']) for r in rows),
                changedStarts=sum(bool(r['outcomes']) for r in rows),
                eligible=sum(r['selection'].get('reason')=='complete' for r in rows),
                targetSolverDisagreements=disagreements, pointsOnChangedStarts=conditional, differences=diffs,
                qualifies=disagreements>=6 and all(d['allOriginGain']>=.05 and d['paired95'][0]>0. for d in diffs.values()))


def run(p):
    for source, expected in p['pins'].items():
        assert digest(ROOT/source)==expected, source
    dest = ROOT/p['output']
    dest.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    build(dest)
    proof = []
    for case in p['fixtures']:
        seat = case['seat']
        data = frames(case['source'])
        own, banks = history(data,seat,case['ply'])
        base, reader = [PrivateQueries(b,ROOT/p['engine'],p['seed']).read(own,banks)
                        for b in (ROOT/p['brain'],dest/'brain')]
        for key in ('choice','positions','rootWorlds','strategy','iterations','expansions'):
            assert base[key] == reader[key], key
        assert reader['choice'] in reader['planReplies'] and set(reader['planReplies'])==set(reader['targetMenu'])
        assert all(abs(sum(d.values())-1)<1e-6 and min(d.values())>=0 for d in reader['planReplies'].values())
        proof.append(dict(seat=seat, native=reader['choice'], actions=len(reader['planReplies'])))
    write(dest/'qualification.json',dict(binary=digest(dest/'brain'),fixture=proof))
    rows = []
    for i, spec in enumerate(p['cases']):
        folder = dest/str(i)
        folder.mkdir()
        data = frames(spec['source'])
        if len(data) <= spec['ply']+1:
            selection = dict(native=None,solver=None,target=None,reason='game ended before landmark')
        else:
            own, banks = history(data,spec['seat'],spec['ply'])
            began = time.monotonic()
            native_reader = PrivateQueries(dest/'brain',ROOT/p['engine'],spec['seed'])
            row = native_reader.read(own,banks)
            queries = PrivateQueries(dest/'brain',ROOT/p['engine'],spec['modelSeed'])
            selection = choose(own,row,queries,p,spec['modelSeed']+520000)
            selection.update(seconds=time.monotonic()-began,privateQueries=1+len(queries.cache))
            # The selector above receives only this seat's past observations,
            # own committed actions, and previous/current clock readings.
        write(folder/'selection.json',selection)
        outcomes = fork(p,spec,data,selection,folder)
        row = spec | dict(selection=selection,outcomes=outcomes)
        write(folder/'receipt.json',row)
        rows.append(row)
        print(i,spec['seat'],selection['reason'],len(outcomes),flush=True)
    write(dest/'result.json',dict(summary=summarize(rows,p['seed']+17),cases=rows))


if __name__=='__main__':
    plan = json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(plan['id']):
        run(plan)
