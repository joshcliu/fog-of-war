"""Collect matched terminal feedback from the target for a private, playable decision rule."""
from contextlib import ExitStack
from pathlib import Path
import json
import math
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_target_response import build as builder, policy
from benchmarks.v8_reply_depth_factorial import study as field

batch, forks, live, shared = field.batch, field.forks, field.live, field.shared


def menu(seat):
    raw = field.read_finished(seat.workers[0], 'LABTARGETMENU')['menu']
    assert raw and all(len(x)==7 and all(math.isfinite(v) for v in x) for x in raw.values())
    return raw


def qualify(plan, dest):
    case = field.base.parent.example(plan)
    references = []
    for name in ('frozenExperiment','baseLaboratory','output'):
        with ExitStack() as scope:
            g, seats, trace = forks.replay_private_prefix(plan, case, ROOT/plan[name]/'brain', 4, scope)
            references.append(trace)
            if name == 'output':
                choices = menu(seats[1])
                assert choices == menu(seats[1])
                assert set(choices) == {m.uci() for m in live.referee.fow_moves(g.board)}
                # This fixture's archived move is terminal. Use the known legal nonterminal move.
                move = case['expert']
                expected, _ = policy.propose(choices,move,plan['qualificationSeed'])
                assert expected != move and expected in choices
                receipts = []
                for tag in ('first','repeat'):
                    receipts.append(forks.continuation(g,seats,case,move,plan['qualificationSeed'],dest,tag,True))
                a,b = receipts
                assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and a['probes']==b['probes']
                assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
    assert references[0]==references[1]==references[2]
    return dict(releaseParity=True, exactFrozenOpponentPolicy=True, repeatedMenu=True, identicalFixedFork=True)


def collect(p, spec, dest):
    row = {k:spec[k] for k in ('index','block','side','turn','split')}
    row['enrolled'] = False
    g = live.Game()
    with ExitStack() as scope:
        seats = field.seats_for(p,spec,scope)
        for ply in range(2*(spec['turn']-1)+spec['side']):
            end = live.end(g)
            if end:break
            end = field.prefix_move(g,seats,spec['opening'][ply] if ply<4 else None)
            if end:break
        end = end or live.end(g)
        live.log_game(dest,'prefix',g,end or dict(result='*',reason='pre-decision'))
        if end:return row | dict(reason='short prefix',outcome=end)
        decision,end = live.decide(g,seats)
        if end:return row | dict(reason='decision failure',outcome=end)
        assert g.seat==spec['side'] and decision['decision']==spec['turn']
        if decision['decisionSource']!='search' or any(s.context is None for s in seats):
            return row | dict(reason='ordinary search or snapshot unavailable')
        prices = menu(seats[g.seat])
        native = decision['move']
        assert set(prices)=={m.uci() for m in live.referee.fow_moves(g.board)}
        alt, propensity = policy.propose(prices,native,spec['proposalSeed'])
        if alt is None:return row | dict(reason='single legal move')
        row.update(enrolled=True,menu=prices,native=native,alternative=alt,
                   proposalProbability=propensity[alt])
        shared.save(dest/'choice-before-outcome.json',row)
        clocks = g.clocks.copy()
        clocks[g.seat] += 2
        records = []
        for i,seed in enumerate(spec['futureSeeds']):
            order = [('native',native),('alternative',alt)]
            random.Random(seed).shuffle(order)
            tails = {k:forks.continuation(g,seats,dict(postDecisionClocks=clocks),move,seed,dest,f'{k}-{i}',False)
                     for k,move in order}
            a,b = tails['native'], tails['alternative']
            assert a['postDecisionClocks']==b['postDecisionClocks'] and a['probes']==b['probes']
            assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
            outcomes = {k:t['outcome'] for k,t in tails.items()}
            records.append(dict(seed=seed,outcomes=outcomes,**{
                k+'Win':int(field.base.points(o,g.seat)==1.) for k,o in outcomes.items()}))
            shared.save(dest/f'pair-{i}.json',tails)
        return row | dict(replicates=records,winDifference=[r['alternativeWin']-r['nativeWin'] for r in records])


def summarize(rows, plan):
    assert sorted(r['index'] for r in rows)==list(range(len(plan['origins'])))
    out = ROOT/plan['output']
    assert all(shared.sha(out/n)==h for n,h in forks.read(out/'build.json').items())
    cases = [r for r in rows if r['enrolled']]
    failures = [(r['index'], 'prefix') for r in rows if r.get('outcome',{}).get('failedSide')]
    for r in cases:
        failures.extend((r['index'],rep['seed'],arm) for rep in r['replicates'] for arm,o in rep['outcomes'].items() if o.get('failedSide'))
    dev = [r for r in cases if r['split']=='development']
    held = [r for r in rows if r['split']=='held-out']
    summary = dict(scheduled=len(rows),enrolled=len(cases),development=len(dev),heldOut=sum(r['enrolled'] for r in held),
                   terminalBranches=4*len(cases),forfeits=failures)
    informative = [r['winDifference'] for r in dev if all(r['winDifference'])]
    summary['developmentBothStreamsNonzero'] = len(informative)
    summary['developmentSameSign'] = sum(a==b for a,b in informative)
    if len(dev)<64 or summary['heldOut']<24 or failures:
        return dict(**summary,qualifiedForWholeGames=False,reason='coverage or reliability gate')
    coef = policy.fit(dev)
    shared.save(out/'weights.json',dict(coefficients=coef.tolist(),trainingOrigins=[r['index'] for r in dev]))
    test = policy.evaluate(held,coef,plan['bootstrapSeed'])
    return dict(**summary,heldOutPolicy=test,qualifiedForWholeGames=(
        test['chosenAlternatives']>=8 and test['scheduledWinRateGain']>=.05 and test['openingPaired95'][0]>0))


if __name__=='__main__':
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT/plan['output']
    if len(sys.argv)==2:
        with (forks.compute_slot(plan['id']),patch.object(batch,'__file__',__file__),
              patch.object(batch.method,'build',builder.build),patch.object(batch,'summarize',summarize),
              patch.object(shared.bounded,'run_logged',field.lanes.run_logged)):
            batch.run(plan,path,out)
    else:
        field.base.parent.configure(plan)
        stage,index = sys.argv[2],int(sys.argv[3])
        dest = out/stage/str(index)
        result = qualify(plan,dest) if stage=='qualification' else collect(plan,plan['origins'][index],dest)
        shared.save(dest/'receipt.json',result)
