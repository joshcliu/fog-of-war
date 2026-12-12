"""Prepare White's first move after v7 successfully blocks the hidden queen."""
from collections import Counter, defaultdict
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
import time
from types import SimpleNamespace

from benchmarks.v7_alias_attack.local_check import Worker, wire
from benchmarks.v7_opening_best_response import certified_queen_prefix as prefix, defended_policy as base
from benchmarks.v7_target_structure import queen_weight_study as weight


ID='local-v7-queen-block-continuations-2026-11-27-v1'
PLAN=base.PLANS/(ID+'.json')
OUT=base.ROOT/'results'/ID
BLOCKS=('b8c6','c7c6')


def public_key(line):
    h=hashlib.sha256(b'v7-opening-v1/white').digest()
    for ply in (0,2,4):
        h=prefix.key(h,'-' if ply==0 else line.moves[ply-2],line.views[0][max(0,ply-1):ply+1])
    return h.hex()


def certificate():
    groups=defaultdict(list)
    a=prefix.Line.start().play('c2c3')
    for first in base.referee.fow_moves(a.board):
        b=a.play(first.uci()).play('d1a4')
        if b.outcome():continue
        for second in base.referee.fow_moves(b.board):
            c=b.play(second.uci())
            if not c.outcome():groups[public_key(c)].append(c)
    panels={}
    for block in BLOCKS:
        reference=a.play('d7d5').play('d1a4').play(block)
        k=public_key(reference)
        group=groups[k]
        assert {l.moves for l in group}=={('c2c3',pawn,'d1a4',block) for pawn in ('d7d5','d7d6')}
        assert all(l.views[0]==reference.views[0] for l in group)
        assert len({tuple(sorted(m.uci() for m in base.referee.fow_moves(l.board))) for l in group})==1
        panels[k]=group
    assert len(panels)==2
    return panels


def register():
    parent=base.PLANS/'local-v7-certified-queen-prefix-2026-11-27-v3.json'
    p=json.loads(parent.read_bytes())
    pins=dict(p['pins'])
    for f in (Path(__file__).resolve(),parent,Path(base.__file__).resolve(),weight.PLAN,weight.OUT/'result.json',
              Path(prefix.__file__).resolve()):
        pins[str(f.relative_to(base.ROOT))]=base.digest(f)
    worlds=certificate()
    base.write(PLAN,dict(id=ID,pins=pins,brain=p['brain'],engine=p['engine'],model=p['model'],
        cert={k:[l.moves for l in ls] for k,ls in worlds.items()},
        dev=[3541011001+2048*i for i in range(6)],assessment=[3542101001+2048*i for i in range(16)],
        bootstrap=3543101001,depth=12,
        question='After Black meets the rare queen threat with a sound block, can an offline continuation chosen against actual frozen-v7 replies improve the position White gets, including the cases where the opponent defends well?',
        design='White can distinguish …Nc6 from …c6. At each of these two White information sets complete fog-legal enumeration leaves exactly two possible histories (Black first played d5 or d6). Use both equally and commit to the same White action across them. Start from the previous separately tested queen opening. Obtain ordinary White proposals and real Black responses from private transcript replays of the normal-clock frozen release worker. Each queried seat is supplied only its private observations, its actual preceding own moves and a synthetic 180-second input bank on every replay turn. No private menu, hidden actions or referee labels are passed to it. All indistinguishable Black histories share a query for each seed. Enumerate every legal White third move in development. Final utility uses official fog outcomes and otherwise a reset depth-12 Stockfish leaf after the actual response. Also evaluate the post-White board alone as a best-defense proxy. This is a private continuation-value proxy; no inferred full-game points.',
        selection='Relative to the native White choices under the same seeds, admit a move only if in both possible worlds its mean post-response utility gain is positive and its mean best-defense proxy decreases by at most .02. Across the two worlds require at least .03 mean response gain and at least .015 excess over the proxy gain. Select one action per key by its minimum world response gain, break ties by mean then move code. Leave ordinary play at ineligible keys. Freeze both choices and the derived standard-input player before held-out replies. If neither key qualifies, preserve the negative result and stop.',
        gate='Use 16 fresh paired query seeds, both keys and all four compatible histories. Include nonchanged decisions and unmodified keys as zeros. Require at least 8 changed White decisions across the two keys, mean response gain >=.03 and excess over proxy >=.015, per-world proxy loss <=.02 and a strictly positive seed-paired 95% lower bound on mean response gain. Stop on missing native search, illegal actions or worker failure. No rerolls. A pass earns fresh timed terminal games comparing the frozen continuation with the same queen opening and ordinary post-block v7; it cannot qualify the old immediate-win gate or establish specialist strength.'))


def private_input(line,side):
    seat=int(side=='black')
    return (side,line.views[seat],line.moves[seat::2])


def action(p,inputs,seed):
    side,views,moves=inputs
    start=int(side=='black')
    assert (len(views)-1)%2==start
    args=SimpleNamespace(brain=str(base.ROOT/p['brain']),engine=str(base.ROOT/p['engine']),
                         seed=seed+(1000000 if start else 0),rounds=0)
    with closing(Worker(args,'candidate',side[0])) as worker:
        for i,ply in enumerate(range(start,len(views),2)):
            deadline=time.monotonic()+180
            worker.send(wire(i+1,moves[i-1] if i else '-','-',180.,deadline,views[max(0,ply-1):ply+1]))
            row=worker.read(deadline+4)
            assert row and row['seq']==i+1 and row['choice']!='-'
    assert len(moves)==i
    return row['choice']


def evaluate(p,panels,seeds,grader,choices=None):
    costs={}; raw=[]; queries=0
    with ThreadPoolExecutor(max_workers=2) as pool:
        for seed in seeds:
            whites={k:pool.submit(action,p,private_input(ls[0],'white'),seed) for k,ls in panels.items()}
            ordinary={k:future.result() for k,future in whites.items()}
            calls={}; tasks=[]
            for k,worlds in panels.items():
                for line in worlds:
                    menu={m.uci() for m in base.referee.fow_moves(line.board)}
                    assert ordinary[k] in menu
                    options=sorted(menu if choices is None else {ordinary[k],choices.get(k,ordinary[k])})
                    for move in options:
                        child=line.play(move)
                        address=(line.moves,move)
                        if address not in costs:costs[address]=grader.value(child.board,'white',child.outcome())
                        q=None
                        if not child.outcome():
                            q=private_input(child,'black')
                            if q not in calls:calls[q]=pool.submit(action,p,q,seed)
                        tasks.append((k,line,move,child,q))
            replies={q:f.result() for q,f in calls.items()}
            queries+=len(replies)+len(ordinary)
            for k,line,move,child,q in tasks:
                reply=replies[q] if q else None
                after=child.play(reply) if reply else child
                value=grader.value(after.board,'white',after.outcome())
                raw.append(dict(key=k,seed=seed,world=line.moves[1],native=ordinary[k],action=move,
                                reply=reply,sound=costs[line.moves,move],value=value))
            print('Finished query seed',seed,'unique Black inputs',len(replies),flush=True)
    return raw,queries


def compare(rows,choice):
    native={(r['seed'],r['world']):r for r in rows if r['action']==r['native']}
    out=[]
    for r in rows:
        target=choice or r['native']
        if r['action']!=target:continue
        n=native[r['seed'],r['world']]
        out.append(dict(seed=r['seed'],world=r['world'],value=r['value']-n['value'],
                        sound=r['sound']-n['sound'],different=target!=n['action']))
    assert len(out)==len(native)
    return out


def summarize(rows):
    by_world={w:[r for r in rows if r['world']==w] for w in ('d7d5','d7d6')}
    value=mean(r['value'] for r in rows)
    sound=mean(r['sound'] for r in rows)
    return dict(value=value,sound=sound,premium=value-sound,worstValue=min(mean(r['value'] for r in v) for v in by_world.values()),
                worstSound=min(mean(r['sound'] for r in v) for v in by_world.values()))


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(base.digest(base.ROOT/k)==v for k,v in p['pins'].items())
    panels=certificate()
    assert {k:[list(l.moves) for l in v] for k,v in panels.items()}==p['cert']
    OUT.mkdir(exist_ok=False)
    os.environ.update(prefix.scorer_env(base.ROOT,sys.executable),FOW_PRIOR_MODEL=str(base.ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    try:
        with base.chess.engine.SimpleEngine.popen_uci([str(base.ROOT/p['engine'])],timeout=30) as e:
            e.configure({'Threads':1,'Hash':16})
            grader=base.Grader(e,p['depth'])
            raw,calls=evaluate(p,panels,p['dev'],grader)
            base.write(OUT/'development.json',dict(rows=raw,queries=calls))
            choices={};summary={}
            for k in panels:
                part=[r for r in raw if r['key']==k]
                ms={r['action'] for r in part}
                report={m:summarize(compare(part,m)) for m in sorted(ms)}
                summary[k]=report
                eligible=[m for m,r in report.items() if r['worstValue']>0 and r['worstSound']>=-.02 and r['value']>=.03 and r['premium']>=.015]
                if eligible:choices[k]=min(eligible,key=lambda m:(-report[m]['worstValue'],-report[m]['value'],m))
            base.write(OUT/'selection.json',dict(choices=choices,allMoves=summary))
            if not choices:
                base.write(OUT/'result.json',dict(qualifies=False,stage='development',choices={}))
                return
            opening=json.loads((base.ROOT/'results/local-v7-short-attack-best-response-2026-11-27-v1/policy.json').read_bytes())
            assert not set(opening['white']).intersection(choices)
            table={'white':opening['white']|choices,'black':{}}
            source=prefix.replace(prefix.player_source(table),'and seq<=2 and not prefix','and seq<=3 and not prefix')
            with (OUT/'player.py').open('x') as f:f.write(source)
            base.write(OUT/'policy.json',table)
            base.write(OUT/'frozen.json',dict(player=base.digest(OUT/'player.py'),policy=base.digest(OUT/'policy.json'),
                                              protocol=base.digest(PLAN)))
            assessed,calls=evaluate(p,panels,p['assessment'],grader,choices)
        base.write(OUT/'assessment.json',dict(rows=assessed,queries=calls))
        changes=[];worst=1.
        for k in panels:
            compared=compare([r for r in assessed if r['key']==k],choices.get(k))
            worst=min(worst,summarize(compared)['worstSound'])
            changes.extend(dict(key=k,**r) for r in compared)
        by_seed=[mean(r['value'] for r in changes if r['seed']==s) for s in p['assessment']]
        rng=random.Random(p['bootstrap'])
        boot=sorted(mean(rng.choices(by_seed,k=len(by_seed))) for _ in range(5000))
        agg=summarize(changes)
        switched=len({(r['key'],r['seed']) for r in changes if r['different']})
        base.write(OUT/'result.json',dict(qualifies=switched>=8 and agg['value']>=.03 and agg['premium']>=.015 and worst>=-.02 and boot[124]>0,
                    stage='assessment',selected=choices,switched=switched,proxy=agg,worstSound=worst,paired95=[boot[124],boot[4874]]))
    except BaseException as exc:
        base.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        with base.compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
