"""Select a persistent line-pressure plan against two rival policies, then play v7."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import make_controller, replace
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v6_tactical_sampler.verify_release import check_native
from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ID='local-v7-persistent-line-plans-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
ZIP=ROOT/'dist/fogitos-v7-tactical32.zip'
MODES=('ordinary','prepare','pin')
KERNELS=('target','solver')
SIDES=('white','black')


def read(p):
    return json.loads(p.read_bytes())


def register():
    parent=PLAN.with_name('local-v7-king-offer-games-2026-11-27-v1.json')
    frozen=read(parent)
    starts=fresh_openings(3725100001)
    for opening in fresh_openings(3725100002):
        if opening not in starts:
            starts.append(opening)
    assert len(starts)>=18
    files=[Path(__file__).resolve(),HERE/'line.hpp',HERE/'contract.cpp',parent,ZIP,
           ROOT/'benchmarks/v7_committed_defender/response.hpp',ROOT/'benchmarks/v5_deadline_reserve/player.py',
           ROOT/'benchmarks/v6_live_forks/controller.py',Path(live.__file__),
           ROOT/'benchmarks/overflow_fork/family.py',ROOT/'benchmarks/v6_tactical_sampler/verify_release.py',
           ROOT/'benchmarks/v6_tactical_sampler/server.py',ROOT/'benchmarks/v6_tactical_sampler/cpu_model.py',
           ROOT/'benchmarks/v6_simulated_belief/data.py',ROOT/'vendor/mit-starter/referee.py',
           ROOT/frozen['brain'],ROOT/frozen['engine'],*sorted((ROOT/frozen['model']).glob('*.npz'))]
    pins={str(path.relative_to(ROOT)):digest(path) for path in files}
    assert all(pins[k]==v for k,v in frozen['pins'].items() if k in pins)
    def blocks(lines,start):
        openings=[line for given in lines for line in ([],given)]
        return [dict(seed=start+2048*i,opening=line) for i,line in enumerate(openings)]
    write(PLAN,{k:frozen[k] for k in ('engine','brain','model')}|dict(id=ID,pins=pins,
        selection=blocks(starts[:6],3725200001),assessment=blocks(starts[6:18],3725400001),
        modelSeed=177510001,orderSeed=177520001,bootstrapSeed=177530001,lanes=2,
        design='Consider three playable policies: ordinary; use a hidden slider with our own movable blocker on the enemy king line; use one with an enemy movable blocker. During the first 18 own decisions the latter two also value hidden-slider control of neighboring king squares. Pay the ordinary solver utility gap in full, never increase immediate represented king-loss mass or reduce terminal winning mass, and require a positive net premium. Source specifies the fixed geometry and 0.20 maximum utility premium. The plan can respond at every own turn; an unsupported or unfinished scoring pass retains the completed choice. All subsequent decisions are ordinary v7.',
        selectionDesign='Each of 12 independent seed blocks plays all three plans in both colors from the same openings, once against the frozen release-source defender and once against a simulated opponent using the moving side’s ordinary search reply probabilities. In both kernels both seats execute the release search with its real 180+2 adaptive clock throughout. The acting side reads only its own private search and observations. Until attacking turn 18, both kernels calculate both replies on every supported exchange. For the solver kernel only, the simulated defender draws from the projected law on modeled roots that produced its post-move sight and exact available menu, receiving no actual board. Unsupported histories and all later turns use ordinary v7. Both kernels retain the actual committed action in both workers across turns. Compare terminal score on all 144 games. Equal workers, clocks, readouts and limits; differing lines may consume different work. Conditional solver probabilities are an approximation, including uniform probabilities at unexpanded defender nodes. Log coverage and whether substituting the defender really changed the move.',
        freeze='Select separately per seat and kernel from the same three plans. A nonordinary plan must beat that kernel’s ordinary plan by at least two of 12 points and actually change at least one decision in four games. Rank eligible plans by total terminal points; break exact ties by prepare then pin. If the target selects ordinary for both seats, stop. Screen any nonordinary target against ordinary v7 even when the solver made the same selection. Interpret a target-model advantage only when the solver kernel changed at least one defending reply in at least six of twelve blocks for the selected target plan in each active seat.',
        assessmentDesign='Freeze both configurations before playing fresh games. 24 seed blocks, half standard starts and half previously unused four-ply openings. Each plays both colors for both selected plans and ordinary against unrestricted submitted v7 release source. Identical per-seat policies reuse exactly one outcome per seed and color. All clocks 180+2, normal solver time. Compute points, W/D/L, forfeits, switches and intervals by resampling entire color-paired seed blocks. Strength screen requires >=60% and strictly positive paired lower 95% bound over ordinary. A target-specific claim additionally needs the lower bound over the solver-selected policy above zero and the selection coverage gate. A pass earns independent Linux verification. The 85% goal needs its own 400-game normal-clock confirmation and replication.',
        resources='Two local timed lanes under the compute slot. One block at a time with randomized arm order, stop admissions on an error or forfeit and keep partial receipts. Fixed-work parity and synthetic geometry tests precede normal-clock simulations. Originals never overwritten.'))


def build():
    src=OUT/'source'
    src.mkdir()
    with ZipFile(ZIP) as z:
        for item in z.namelist():
            f=Path(item)
            if f.parent==Path('native') and f.suffix in ('.cpp','.hpp','.inc'):
                (src/f.name).write_bytes(z.read(item))
    shutil.copyfile(ROOT/'benchmarks/v7_committed_defender/response.hpp',src/'commitment.hpp')
    for name in ('line.hpp','contract.cpp'):
        shutil.copyfile(HERE/name,src/name)
    brain=src/'brain.cpp'
    code=replace(brain.read_text(),'using namespace obscuro;',
                 '#include "commitment.hpp"\n#include "line.hpp"\nusing namespace obscuro;')
    marker='choice=uci(result.first);m=std::move(result.second);'
    brain.write_text(replace(code,marker,marker+'''
                        if (!prefix && seq<=18)
                            choice=uci(line_plans::read(*bot,result.first,deadline,m));'''))
    for name in ('brain','contract'):
        subprocess.run(['c++','-std=c++17','-O3','-pthread',src/(name+'.cpp'),'-o',OUT/name],check=True)
    for name,mode,role in [('defender','ordinary','defender'),
                           *((f'{role}-{mode}',mode,role) for role in ('actor','playing') for mode in MODES)]:
        launcher=OUT/name
        with launcher.open('x') as f:
            args=['env','FOW_LINE_PLAN='+mode,'FOW_LINE_READOUT='+role,str(OUT/'brain')]
            f.write('#!/bin/sh\nexec '+shlex.join(args)+' "$@"\n')
        launcher.chmod(0o755)


class SimulatedDefense:
    def __init__(self,kernel,seed):
        self.kernel=kernel
        self.seed=seed
        self.forecast={}
        self.history=hashlib.sha256(b'v7-private-defender').digest()

    def choose(self,views,previous,turn,native,info):
        self.history=hashlib.sha256(self.history+('|'+previous+'|'+'|'.join(views)).encode()).digest()
        legal=info.get('lineMenu',{})
        key='|'.join((views[-1],*sorted(legal)))
        law=self.forecast.get(key)
        self.forecast={}
        if not law or native not in legal:
            return native
        if set(law)!=set(legal) or any(not math.isfinite(w) or w<0 for w in law.values()) or sum(law.values())<=0:
            raise ValueError('invalid conditional opponent law')
        options=sorted(law)
        rng=random.Random(self.history+str(self.seed).encode())
        solver=rng.choices(options,weights=[law[m] for m in options])[0]
        info.update(modeledReply=solver,frozenReply=native,replyCoverage=sum(law.values()))
        return solver if self.kernel=='solver' else native


def defender_controller():
    source=Path(live.player.__file__).read_text()
    marker="            actual='-' if prefix"
    return make_controller(replace(source,marker,'''            if not prefix:
                choice=args.simulated.choose(views,actual,seq,choice,info)
'''+marker))


def check_simulator():
    view='?'*64
    key=view+'|a2a3|b2b3'
    receipts={}
    for kernel in KERNELS:
        sim=SimulatedDefense(kernel,123)
        sim.forecast={key:{'a2a3':0.,'b2b3':1.}}
        info={'lineMenu':{'a2a3':1.,'b2b3':1.}}
        first=sim.choose([view],'-',1,'a2a3',info)
        assert first==('b2b3' if kernel=='solver' else 'a2a3') and info['modeledReply']=='b2b3'
        assert sim.choose([view],first,2,'a2a3',dict(lineMenu=info['lineMenu']))=='a2a3'
        for sight,menu in [(view,{'a2a3':1.}),('K'+view[1:],info['lineMenu'])]:
            sim.forecast={key:{'a2a3':0.,'b2b3':1.}}
            assert sim.choose([sight],first,3,'a2a3',dict(lineMenu=menu))=='a2a3'
        receipts[kernel]=dict(native='a2a3',proposed='b2b3',actual=first)
    return receipts


def game(p,stage,block,side,mode,kernel,folder,fixed=0):
    folder.mkdir()
    g=live.Game()
    fixture=p[stage][block]
    # Model sampling uses its own stream; policy receives no actual defender seed.
    sim=SimulatedDefense(kernel,p['modelSeed']+4096*block+side)
    simulated=(stage=='selection')
    n_switch=n_covered=n_would_change=0
    costs=[]
    with ExitStack() as scope:
        seats=[]
        for i,name in enumerate(SIDES):
            if i==side:
                brain=OUT/(('actor-' if simulated else 'playing-')+mode)
                if not simulated and mode=='ordinary':
                    brain=ROOT/p['brain']
            else:
                brain=OUT/'defender' if simulated else ROOT/p['brain']
            args=SimpleNamespace(brain=str(brain),engine=str(ROOT/p['engine']),seed=fixture['seed']+1000000*i,
                                 rounds=fixed,role='candidate',laboratory=True,simulated=sim)
            controller=defender_controller() if i!=side and simulated else live.CONTROL
            seat=live.Seat(controller,args,name[0])
            seats.append(seat);scope.callback(seat.close)
        while (end:=live.end(g)) is None:
            idx=g.seat
            ply=len(g.trace)
            prefix=fixture['opening']
            if ply<len(prefix):
                assert seats[idx].gen.send('prefix '+prefix[ply]) is None
            turn,end=live.decide(g,seats)
            if end:
                break
            if ply<len(prefix):
                assert turn['move']==prefix[ply] and turn['decisionSource']=='prefix'
            if idx==side:
                # These are hypothetical opposing observations in the actor's own search.
                law=turn.pop('lineLaw',{})
                if simulated:
                    sim.forecast=law
                if law:
                    turn['replyViewClasses']=len(law)
                if 'lineSeconds' in turn:
                    costs.append(turn['lineSeconds'])
                n_switch+=turn.get('lineNative',turn['move'])!=turn['move']
            elif 'modeledReply' in turn:
                n_covered+=1
                n_would_change+=turn['modeledReply']!=turn['frozenReply']
            turn.pop('lineMenu',None)
            if (end:=live.commit(g,turn)) is not None:
                break
    live.log_game(folder,'game',g,end)
    score=end['result']
    points=.5 if score=='1/2-1/2' else float(score==('1-0','0-1')[side])
    row=dict(block=block,seed=fixture['seed'],side=side,plan=mode,kernel=kernel,points=points,
             outcome=end,plies=len(g.trace),switches=n_switch,matchedReplies=n_covered,
             differingReplies=n_would_change,readoutSeconds=sum(costs),endClocks=g.clocks,
             maxReadoutSeconds=max(costs,default=0.))
    write(folder/'receipt.json',row)
    if end['failedSide'] is not None:
        raise RuntimeError(f'{folder.name}: {end}')
    audit_frames(dict(frames=g.frames,**end),800)
    assert all(min(f['clocks'])>0 for f in g.frames)
    return row


def select(rows,p):
    selected={}
    stats={}
    for kernel in KERNELS:
        chosen=[]
        for side in (0,1):
            cells={}
            for mode in MODES:
                group=[r for r in rows if (r['kernel'],r['side'],r['plan'])==(kernel,side,mode)]
                assert {r['block'] for r in group}==set(range(len(p['selection']))) and len(group)==len(p['selection'])
                cells[mode]=dict(points=sum(r['points'] for r in group),switchGames=sum(r['switches']>0 for r in group),
                                 blocksWithDifferentReply=sum(r['differingReplies']>0 for r in group))
            viable=[m for m in MODES[1:] if cells[m]['switchGames']>=4 and cells[m]['points']>=cells['ordinary']['points']+2]
            chosen.append(max(viable,key=lambda m:cells[m]['points']) if viable else 'ordinary')
            stats[kernel+'-'+SIDES[side]]=cells
        selected[kernel]=chosen
    coverage=all(stats['solver-'+SIDES[i]][mode]['blocksWithDifferentReply']>=6
                 for i,mode in enumerate(selected['target']) if mode!='ordinary')
    return dict(selected=selected,stats=stats,coverage=coverage)


def assess(rows,frozen,p):
    picks=frozen['selected']|{'ordinary':['ordinary','ordinary']}
    scores={}; stats={}
    for arm,pair in picks.items():
        group=[r for r in rows if r['plan']==pair[r['side']]]
        assert len(group)==2*len(p['assessment'])
        scores[arm]=[sum(r['points'] for r in group if r['block']==b)/2 for b in range(len(p['assessment']))]
        points=[r['points'] for r in group]
        stats[arm]=dict(points=sum(points),wdl=[points.count(x) for x in (1,.5,0)],
                        byColor=[sum(r['points'] for r in group if r['side']==i) for i in (0,1)])
    intervals={}
    for arm in ('ordinary','solver'):
        deltas=[a-b for a,b in zip(scores['target'],scores[arm],strict=True)]
        rng=random.Random(p['bootstrapSeed'])
        boot=sorted(sum(rng.choices(deltas,k=len(deltas)))/len(deltas) for _ in range(10000))
        intervals[arm]=dict(mean=sum(deltas)/len(deltas),paired95=[boot[249],boot[9749]])
    qualified=stats['target']['points']>=.6*2*len(p['assessment']) and intervals['ordinary']['paired95'][0]>0
    return dict(stats=stats,paired=intervals,uniqueGames=len(rows),forfeits=0,screenPassed=qualified,
                targetSpecific=qualified and frozen['coverage'] and intervals['solver']['paired95'][0]>0)


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    for key in ('FOW_LINE_PLAN','FOW_LINE_READOUT'):
        os.environ.pop(key,None)
    try:
        build()
        contract=subprocess.check_output([OUT/'contract'],text=True).strip()
        parity={s:check_native(s,[(b,ROOT/p['engine'],dict(os.environ)) for b in (ROOT/p['brain'],OUT/'brain')]) for s in SIDES}
        write(OUT/'qualification.json',dict(plan=digest(PLAN),geometry=contract,parity=parity,replyChannels=check_simulator(),
              executable=digest(OUT/'brain'),model=p['model'],provenance=p['pins'][str(ZIP.relative_to(ROOT))]))
        for stage in ('selection','assessment'):
            dest=OUT/stage
            dest.mkdir()
            rows=[]
            for b in range(len(p[stage])):
                if stage=='selection':
                    specs=[(b,side,m,k) for side in (0,1) for m in MODES for k in KERNELS]
                else:
                    assert digest(OUT/'frozen.json')==frozen_hash
                    specs=[(b,i,m,'target') for i in (0,1) for m in sorted({'ordinary',*(modes[i] for modes in frozen['selected'].values())})]
                random.Random(p['orderSeed']+p[stage][b]['seed']).shuffle(specs)
                # Admit in waves so a failure cannot enqueue the rest of the block.
                with ThreadPoolExecutor(max_workers=p['lanes']) as pool:
                    for j in range(0,len(specs),p['lanes']):
                        futures=[pool.submit(game,p,stage,b,i,m,k,dest/f'{b:02d}-{SIDES[i]}-{m}-{k}')
                                 for _,i,m,k in specs[j:j+p['lanes']]]
                        rows.extend(f.result() for f in futures)
                write(dest/f'block-{b:02d}.json',rows[-len(specs):])
                print(stage,b+1,'blocks',len(rows),'games',flush=True)
            if stage=='selection':
                frozen=select(rows,p)
                write(OUT/'frozen.json',frozen)
                frozen_hash=digest(OUT/'frozen.json')
                if frozen['selected']['target']==['ordinary','ordinary']:
                    write(OUT/'result.json',dict(selectionGames=len(rows),assessmentGames=0,
                          decision='no target-selected challenger',frozen=frozen_hash))
                    return
            else:
                write(OUT/'result.json',assess(rows,frozen,p)|dict(frozen=frozen_hash))
    except BaseException as exc:
        write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(read(PLAN))
    else:
        raise SystemExit('use register or no arguments')
