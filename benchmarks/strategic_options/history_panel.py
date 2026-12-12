"""Blind transfer panel comparing two root populations with identical physical support."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from time import monotonic
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import HERE,MODEL,RATES,compile_model,root_weights,tracker,weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.replay import impacts
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read,sha

ARMS=('uniform','history','reply','both')
SOURCE=ROOT/'results/sketch5-threat-reply-2026-11-16-rc1'
ARCHIVE=ROOT/'results/local-strategic-options-2026-11-17-v1'


def parity(out):
    fixture=read(ARCHIVE/'package-fixture.json')
    row=fixture['row'];view=fixture['view'];worlds=row['roots']
    summary=[]
    for name in ('before','after'):
        base=Options(out/(name+'.so'),*model_paths())
        current,tables=base.decide(row,view,monotonic()+6.)
        all_one=weighted_solver(base,[1.]*len(worlds))
        info,also=all_one.decide(row,view,monotonic()+6.)
        assert current==info and tables==also
        # Integer-mass identity for an action over hidden histories. Compare
        # explicitly duplicated boards to the identical weighted support.
        fens=worlds[:6];weights=[1,1,2,1,3,1];expanded=[f for i,f in enumerate(fens) for _ in range(weights[i])]
        menu=sorted(current['profiles'])
        x,_=base.profile(expanded,view,menu,monotonic()+6.)
        y,_=weighted_solver(base,weights).profile(fens,view,menu,monotonic()+6.)
        assert max(abs(a-b) for m in menu for a,b in zip(x[m],y[m]))<1e-10
        delta=0.;branches=0
        for move in menu:
            a,_=base.evaluate(expanded,view,move,monotonic()+6.)
            b,_=weighted_solver(base,weights).evaluate(fens,view,move,monotonic()+6.)
            assert a['byView'].keys()==b['byView'].keys()
            delta=max(delta,abs(a['value']-b['value']))
            for h,(m,p) in a['byView'].items():
                m2,p2=b['byView'][h]
                assert abs(p-p2)<1e-10
                # Exact ties can select alternate moves under different sum orders.
                # Reject differences here as well on this deterministic fixture.
                assert m==m2,(move,h,m,m2)
                branches+=1
        assert delta<1e-9
        summary.append(dict(method=name,ordinary=current['move'],branches=branches,maxValueDifference=delta))
    return summary


def case(job):
    spec,out,opening=job
    folder=SOURCE/'release'/spec['id']/'game'
    white=spec['color']=='white'
    view=[f[spec['color']] for f in read(folder/'replay.json')['frames']]
    temporal=tracker(white);seen=-1;used=set();rows=[]
    before,after=[Options(out/(name+'.so'),*model_paths()) for name in ('before','after')]
    scans=0
    for row in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines()):
        ply=row['ply'];window=(ply-16)//20
        if ply>95:break
        while seen<ply:
            seen+=1;temporal.observe(view[seen])
        if window<0 or window in used:continue
        scans+=1
        probe,_=before.decide(row,view[ply],monotonic()+.25)
        if probe['reason'] not in ('ordinary preferred','changed'):continue
        used.add(window)
        w=root_weights(temporal,row['roots'])
        assert len(w)==len(row['roots']) and abs(sum(w)-len(w))<1e-9
        results={}
        order=list(ARMS);k=(spec['seed']+window)%4
        for arm in order[k:]+order[:k]:
            started=monotonic()
            model=before if arm in ('uniform','history') else after
            if arm in ('history','both'):
                # Recompute weight construction under the timed budget.
                model=weighted_solver(model,root_weights(temporal,row['roots']))
            info,_=model.decide(row,view[ply],started+.25)
            results[arm]=dict(move=info['move'],reason=info['reason'],elapsed=monotonic()-started,
                              values=info.get('values'),attack=info.get('attack'),escape=info.get('escape'))
        rows.append(dict(ply=ply,ordinary=row['move'],actions=results,roots=len(w),maxWorldWeight=max(w)))
    return dict(game=str(folder.relative_to(ROOT)),seed=spec['seed'],seat=spec['color'],opening=opening,scanned=scans,rows=rows)


def main():
    design=read(HERE/'history-plans-design.json')
    out=ROOT/'results'/design['id'];out.mkdir(exist_ok=False)
    write_new(out/'design.json',design)
    for kind in [False,True]:compile_model(out,kind)
    write_new(out/'parity.json',parity(out))
    blocked=[read(ARCHIVE/f) for f in read(ARCHIVE/'sealed.json')]
    seeds={g['seed'] for g in blocked};opens={g['opening'] for g in blocked}
    short=ROOT/'results/sketch5-strategic-options-fast-2026-11-17-rc1'
    for folder in (short/'option').glob('*/game'):
        seeds.add(read(folder/'spec.json')['seed']);frames=read(folder/'replay.json')['frames']
        opens.add(' '.join(f['move'] for f in frames[1:9]))
    jobs=[]
    for spec in read(SOURCE/'protocol.json')['games']:
        if spec['arm']!='release' or spec['stage']!='population' or spec['seed'] in seeds:continue
        folder=SOURCE/'release'/spec['id']/'game'
        frames=read(folder/'replay.json')['frames']
        opening=' '.join(f['move'] for f in frames[1:9])
        if opening not in opens and len(frames)>=9:jobs.append((spec,out,opening))
    pins=[Path(__file__),HERE/'history-plans-design.json',HERE/'history_plans.py',HERE/'options.cpp',
          HERE/'fast_leaf.hpp',HERE/'reply_material.hpp',HERE/'policy.py',MODEL,RATES,*model_paths(),
          ROOT/'native/belief.cpp',ROOT/'benchmarks/contextual_search/history.cpp',SOURCE/'protocol.json',
          out/'before.so',out/'after.so',*(SOURCE/'release'/s['id']/'game'/n for s,_,_ in jobs for n in ('replay.json','candidate.jsonl'))]
    digests={str(p.relative_to(ROOT)):sha(p) for p in pins};write_new(out/'pins.json',digests)
    with ProcessPoolExecutor(max_workers=6) as pool:
        for i,g in enumerate(pool.map(case,jobs)):write_new(out/f'private-{i:03d}.json',g)
    files=sorted(out.glob('private-*.json'));write_new(out/'sealed.json',{f.name:sha(f) for f in files})
    counts=Counter();reasons=defaultdict(Counter);seedset=set();openings=set();changed=set();positions=[];number=0
    for f in files:
        game=read(f)
        if not game['rows']:continue
        seedset.add(game['seed']);openings.add(game['opening'])
        board=FowBoard();reps=Counter([position_key(board)])
        frames=read(ROOT/game['game']/'replay.json')['frames'];last=0
        for row in game['rows']:
            ply=row['ply'];number+=1
            for frame in frames[last+1:ply+1]:
                board.push_uci(frame['move']);reps[position_key(board)]+=1
            last=ply
            assert observation(board,board.turn)==frames[ply][game['seat']]
            original=row['actions']['uniform']['move'];detail={}
            for arm,info in row['actions'].items():
                reason=info['reason'];reasons[arm][reason]+=1
                complete=reason in ('changed','ordinary preferred','no contrasting plans') and info['elapsed']<=.26
                counts[arm+'Complete']+=complete
                counts[arm+'Changes']+=complete and info['move']!=original
                if arm=='both' and complete and info['move']!=original:changed.add(game['opening'])
                detail[arm]=impacts(board,info['move'],reps)
            positions.append(dict(game=game['game'],ply=ply,moves=detail))
    passed=number>=20 and len(seedset)>=8 and len(openings)>=4 and counts['bothComplete']>=.8*number and len(changed)>=4
    report=dict(sourceGames=len(files),positions=number,seeds=len(seedset),openings=len(openings),
                changedOpenings=len(changed),counts=counts,reasons=reasons,passed=passed)
    write_new(out/'actual.json',positions)
    assert all(sha(ROOT/n)==h for n,h in digests.items())
    write_new(out/'review.json',report)
    print(report)


if __name__=='__main__':
    with compute_slot('independent transfer of history weighted, reply aware two-decision planning'):
        main()
