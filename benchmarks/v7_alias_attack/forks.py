"""At the first private switch, play out native and structural choices with v7 tails."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack import build as player
from benchmarks.v8_reply_depth_factorial import study as field

batch, forks, live, shared = field.batch, field.forks, field.live, field.shared


def build(plan, out):
    with TemporaryDirectory(dir=out) as scratch:
        temp=Path(scratch)
        player.build(ROOT/plan['frozenExperiment']/'sources',temp)
        brain=temp/'sources/brain.cpp'
        code=replace(brain.read_text(), 'bool empty=false;', 'bool empty=false; bool aliasSpent=false;')
        code=replace(code,'if (!prefix && aliasMode','if (!prefix && !aliasSpent && aliasMode')
        code=replace(code,'m.set("aliasSeconds",now()-began);',
                     'aliasSpent = choice != uci(result.first); m.set("aliasSeconds",now()-began);')
        marker='            size_t seq,count;'
        code=replace(code,marker,'''            if (line=="LABALIASSPENT") {
                std::cout<<(aliasSpent?"{\\"used\\":true}":"{\\"used\\":false}")<<std::endl;
                continue;
            }
'''+marker)
        brain.write_text(code)
        forkable(brain.parent,out)
    files=[out/'brain',*(p for p in (out/'sources').iterdir() if p.is_file())]
    shared.save(out/'build.json',{str(f.relative_to(out)):shared.sha(f) for f in files})


def qualify(plan, dest):
    case=field.base.parent.example(plan)
    traces=[]
    with patch.dict(os.environ,{'FOGITOS_ALIAS_ATTACK':'0'}):
        for source in ('frozenExperiment','baseLaboratory','output'):
            with ExitStack() as scope:
                g,seats,trace=forks.replay_private_prefix(plan,case,ROOT/plan[source]/'brain',4,scope)
                traces.append(trace)
                if source=='output':
                    assert field.read_finished(seats[1].workers[0],'LABALIASSPENT')=={'used':False}
                    tails=[forks.continuation(g,seats,case,case['expert'],plan['qualificationSeed'],
                                             dest,tag,True) for tag in ('native','repeat')]
                    a,b=tails
                    assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and a['probes']==b['probes']
                    assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
    assert traces[0]==traces[1]==traces[2]
    return dict(releaseParity=True,identicalFork=True)


def origin(plan, spec, dest):
    game=live.Game()
    result=dict(index=spec['index'],block=spec['block'],side=spec['side'],forked=False)
    counts=Counter()
    with ExitStack() as scope, patch.dict(os.environ,{'FOGITOS_ALIAS_ATTACK':'1'}):
        seats=field.seats_for(plan,spec,scope)
        for ply,forced in enumerate(spec['opening']):
            assert live.end(game) is None and field.prefix_move(game,seats,forced) is None
        while not live.end(game) and len(game.trace)<2*plan['ownTurnLimit']:
            side=game.seat
            row,early=live.decide(game,seats)
            if early:
                live.log_game(dest,'prefix',game,early)
                return result | dict(reason='prefix forfeit',outcome=early,counts=counts)
            if side != spec['side']:
                assert 'aliasOrdinary' not in row
            else:
                counts['turns']+=1
                counts['complete']+=int(row.get('aliasComplete',False))
                counts['expired']+=int(row.get('aliasExpired',False))
                counts['tactics']+=int(row.get('aliasPositiveTactics',0)>0)
            if row.get('aliasSwitch'):
                moves={'native':row['aliasOrdinary'],'structural':row['move']}
                assert row['aliasComplete'] and side==spec['side'] and len(set(moves.values()))==2
                receipt={'moves':moves,'ply':len(game.trace),'decision':row,'clocks':game.clocks,
                         'counts':dict(counts),'futureSeeds':spec['futureSeeds']}
                shared.save(dest/'choice-before-outcome.json',receipt)
                live.log_game(dest,'prefix',game,dict(result='*',reason='first structural change'))
                if any(s.context is None for s in seats):
                    return result | dict(reason='snapshot unavailable after switch',counts=counts,unresolved=True)
                assert field.read_finished(seats[side].workers[0],'LABALIASSPENT')=={'used':True}
                clocks=game.clocks.copy(); clocks[side]+=2
                pairs=[]
                for i,seed in enumerate(spec['futureSeeds']):
                    order=list(moves)
                    random.Random(seed).shuffle(order)
                    tails={k:forks.continuation(game,seats,dict(postDecisionClocks=clocks),moves[k],seed,
                                                dest,f'{k}-{i}',False) for k in order}
                    a,b=tails['native'],tails['structural']
                    assert a['postDecisionClocks']==b['postDecisionClocks'] and a['probes']==b['probes']
                    assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
                    shared.save(dest/f'pair-{i}.json',tails)
                    pairs.append({k:t['outcome'] for k,t in tails.items()})
                return result | dict(forked=True,reason='forked',moves=moves,counts=counts,replicates=pairs)
            early=live.commit(game,row)
            if early:
                live.log_game(dest,'prefix',game,early)
                return result | dict(reason='prefix ended',outcome=early,counts=counts)
        end=live.end(game)
        live.log_game(dest,'prefix',game,end or dict(result='*',reason='decision horizon'))
        return result | dict(reason='game ended' if end else 'turn limit',outcome=end or {},counts=counts)


def summarize(rows,p):
    assert sorted(r['index'] for r in rows)==list(range(len(p['origins'])))
    out=ROOT/p['output']
    for path,h in forks.read(out/'build.json').items():
        assert shared.sha(out/path)==h,path
    failures=[]
    totals={k:Counter() for k in ('native','structural')}
    change=Counter()
    blocks={}
    for r in rows:
        effect=0.
        if r.get('outcome',{}).get('failedSide') or r.get('unresolved'):
            failures.append([r['index'],r['reason']])
        if r['forked']:
            assert len(r['replicates'])==2
            for rep in r['replicates']:
                points={}
                for k,o in rep.items():
                    if o.get('failedSide'):failures.append([r['index'],k,o['reason']])
                    points[k]=field.base.points(o,r['side'])
                    totals[k]['games']+=1
                    totals[k]['points']+=points[k]
                    totals[k]['W' if points[k]==1 else 'D' if points[k]==.5 else 'L']+=1
                    totals[k][('whitePoints','blackPoints')[r['side']]]+=points[k]
                delta=points['structural']-points['native']
                effect+=delta/2
                change['improved' if delta>0 else 'worsened' if delta<0 else 'unchanged']+=1
                change['lossToWin']+=delta==1
                change['winToLoss']+=delta==-1
        group=blocks.setdefault(r['block'],{})
        assert r['side'] not in group
        group[r['side']]=effect
    assert all(set(b)=={0,1} for b in blocks.values())
    deltas=[sum(blocks[i].values())/2 for i in sorted(blocks)]
    rng=random.Random(p['bootstrapSeed'])
    strata=[deltas[::2],deltas[1::2]]
    boot=sorted(sum(sum(rng.choices(s,k=len(s))) for s in strata)/len(deltas) for _ in range(10000))
    gain=sum(deltas)/len(deltas); lo,hi=boot[249],boot[9749]
    n=sum(r['forked'] for r in rows)
    return dict(scheduled=len(rows),switchedOrigins=n,conditionalScores=totals,transitions=change,
                nominalPairedGainPerStart=gain,openingPaired95=[lo,hi],failures=failures,
                qualifiesForWholeGames=not failures and n>=12 and gain>=.05 and lo>0)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve(); p=forks.read(path)
    out=ROOT/p['output']
    if len(sys.argv)==2:
        with (forks.compute_slot(p['id']),patch.object(batch,'__file__',__file__),
              patch.object(batch.method,'build',build),patch.object(batch,'summarize',summarize),
              patch.object(shared.bounded,'run_logged',field.lanes.run_logged)):
            batch.run(p,path,out)
    else:
        field.base.parent.configure(p)
        stage,index=sys.argv[2],int(sys.argv[3]); dest=out/stage/str(index)
        shared.save(dest/'receipt.json',qualify(p,dest) if stage=='qualification' else origin(p,p['origins'][index],dest))
