"""Play the unchanged commitment specialist only after its private prediction gate."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
from statistics import mean
import sys
from types import SimpleNamespace

from benchmarks.v6_live_forks import family as live
from benchmarks.v7_committed_defender import study
from benchmarks.v7_fresh_grid.register import fresh_openings

ID='local-v7-committed-defender-games-2026-11-27-v1'
PLAN=study.PLAN.with_name(ID+'.json')
OUT=study.ROOT/'results'/ID
SIDES=('white','black')


def register():
    parent=json.loads(study.PLAN.read_bytes())
    held={r['family'] for r in parent['cases']}
    scripts=[]
    for seed in range(3498401501,3498401521):
        for line in fresh_openings(seed):
            family=' '.join(line[:2])
            if family in held:continue
            held.add(family)
            scripts.append(line)
            if len(scripts)==6:break
        if len(scripts)==6:break
    assert len(scripts)==6
    files=[study.PLAN,Path(__file__).resolve(),Path(live.__file__).resolve(),
           study.ROOT/'benchmarks/overflow_fork/family.py',study.ROOT/'benchmarks/v6_live_forks/controller.py']
    study.write(PLAN,dict(id=ID,parent=parent['id'],pins=parent['pins']|{str(f.relative_to(study.ROOT)):study.digest(f) for f in files},
         seeds=[3498511101+2048*i for i in range(12)],orderSeed=3498621101,bootstrap=3498621171,
         openings=[line for script in scripts for line in ([],script)],
         design='Require a positive locked parent diagnostic and its qualified binary hash. Each of 12 fresh blocks has both colors of specialist versus released v7 and both corresponding v7 self-play controls. Six initial positions and six four-ply prescribed opening families. Use release-source native Mac worker, original referee and 180+2. Two CPU match lanes with counterbalanced randomized order in each block. Charge all postprocessing and prefix work. Store all private metrics, replays and clocks. Preserve failures. Zero game-forfeits on either side and zero audit errors required.',
         gate='At least 15/24, >=4 games where response pricing changed a move and strictly positive opening-paired lower 95% bound against matched ordinary v7. Stratify paired bootstrap by natural/scripted block. Passing earns fresh Linux confirmation. Mark failed prerequisites as skipped; no score, automatic promotion, subsequent seed retries or arena submission.'))


def match(parent,seed,opening,side,arm):
    dest=OUT/f'{seed}-{side}-{arm}'
    dest.mkdir()
    g=live.Game()
    with ExitStack() as scope:
        seats=[]
        for s,name in enumerate(SIDES):
            binary=study.OUT/'brain' if s==side and arm=='specialist' else study.ROOT/parent['brain']
            args=SimpleNamespace(brain=str(binary),engine=str(study.ROOT/parent['engine']),seed=seed+1000000*s,
                                 rounds=0,role='candidate',laboratory=True)
            seat=live.Seat(live.CONTROL,args,name[0])
            scope.callback(seat.close)
            seats.append(seat)
        outcome=None
        for prescribed in opening:
            assert live.end(g) is None
            assert seats[g.seat].gen.send('prefix '+prescribed) is None
            row,outcome=live.decide(g,seats)
            if outcome:break
            assert row['move']==prescribed and row['decisionSource']=='prefix'
            outcome=live.commit(g,row)
            if outcome:break
        if outcome is None:outcome=live.play(g,seats)
    assert outcome and outcome['result'] in ('1-0','0-1','1/2-1/2')
    live.log_game(dest,'game',g,outcome)
    points=.5 if outcome['result']=='1/2-1/2' else float(outcome['result']==('1-0','0-1')[side])
    row=dict(side=SIDES[side],arm=arm,opening=opening,seed=seed,points=points,outcome=outcome,
             switches=[],statusCounts=Counter(),sources=Counter(),replay=study.digest(dest/'game.json.gz'))
    board=live.referee.FowBoard()
    reps=Counter([live.referee.position_key(board)])
    assert len(g.frames)==len(g.trace)+1
    for i,t in enumerate(g.trace):
        seat=i%2
        before=g.frames[i]['clocks'];after=g.frames[i+1]['clocks']
        assert abs(t['bank']-before[seat])<2e-5 and 0<after[seat]<=before[seat]+2.001 and after[1-seat]==before[1-seat]
        assert live.referee.outcome(board,reps) is None and t['side']==SIDES[seat]
        action=board.parse_uci(t['move'])
        assert action in live.referee.fow_moves(board)
        board.push(action)
        reps[live.referee.position_key(board)]+=1
        assert g.frames[i+1]==live.referee.make_frame(board,after,t['move'])
        if i<len(opening):assert t['move']==opening[i]
        eligible=arm=='specialist' and side==seat and t['decisionSource']=='search'
        assert ('commitStatus' in t)==eligible
        if eligible:
            row['statusCounts'][t['commitStatus']]+=1
            if t['commitStatus']=='complete' and t['commitNative']!=t['move']:
                assert t['commitGain']>0
                row['switches'].append(dict(ply=i+1,native=t['commitNative'],move=t['move'],premium=t['commitGain']))
        row['sources'][t['decisionSource']]+=1
    if not outcome['failedSide']:
        assert live.referee.outcome(board,reps)==(outcome['result'],outcome['reason'])
    study.write(dest/'receipt.json',row)
    if outcome['failedSide']:raise RuntimeError(f'forfeit at {dest.name}: {outcome}')
    return row


def run():
    p=json.loads(PLAN.read_bytes())
    parent=json.loads(study.PLAN.read_bytes())
    assert all(study.digest(study.ROOT/k)==v for k,v in p['pins'].items())
    gate=study.OUT/'result.json'
    if not gate.is_file():raise SystemExit('awaiting private forecast result')
    OUT.mkdir(exist_ok=False)
    if not json.loads(gate.read_bytes())['qualifies']:
        study.write(OUT/'decision.json',dict(played=0,reason='offline gate failed',parent=study.digest(gate)))
        return
    binary=study.OUT/'brain'
    sha=study.digest(binary)
    assert sha==json.loads((study.OUT/'qualification.json').read_bytes())['binary']
    study.write(OUT/'frozen.json',dict(brain=sha,parent=study.digest(gate),plan=study.digest(PLAN)))
    os.environ.update(study.scorer_env(study.ROOT,sys.executable),FOW_PRIOR_MODEL=str(study.ROOT/parent['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',FOGITOS_COMMIT_REPLY='1')
    blocks=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for seed,opening in zip(p['seeds'],p['openings'],strict=True):
            order=[(side,arm) for side in (0,1) for arm in ('ordinary','specialist')]
            random.Random(seed+p['orderSeed']).shuffle(order)
            futures=[pool.submit(match,parent,seed,opening,side,arm) for side,arm in order]
            try:blocks.append([f.result() for f in futures])
            except BaseException:
                for f in futures:f.cancel()
                raise
    arms={}
    for arm in ('ordinary','specialist'):
        group=[r for block in blocks for r in block if r['arm']==arm]
        pts=[r['points'] for r in group]
        arms[arm]=dict(points=sum(pts),wdl=[pts.count(x) for x in (1,.5,0)],
             byColor={s:sum(r['points'] for r in group if r['side']==s) for s in SIDES},
             changedGames=sum(bool(r['switches']) for r in group))
    diffs=[sum(r['points']*(1 if r['arm']=='specialist' else -1) for r in group)/2 for group in blocks]
    rng=random.Random(p['bootstrap'])
    bootstrap=sorted(mean(rng.choices(diffs[::2],k=6)+rng.choices(diffs[1::2],k=6)) for _ in range(10000))
    assert study.digest(binary)==sha
    a=arms['specialist']
    study.write(OUT/'result.json',dict(arms=arms,forfeits=0,physicalGames=48,pairedGain=mean(diffs),
                paired95=[bootstrap[249],bootstrap[9749]],qualifies=a['points']>=15 and a['changedGames']>=4 and bootstrap[249]>0))


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        with study.compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
