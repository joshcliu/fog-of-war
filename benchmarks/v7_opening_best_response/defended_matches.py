"""Test the sealed private substitution player through complete 180+2 games."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import make_controller
from benchmarks.v7_alias_attack.local_check import scorer_env
from benchmarks.v7_opening_best_response import defended_policy as study

ROOT=study.ROOT
ID='local-v7-defended-substitution-games-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def register():
    parent=json.loads(study.PLAN.read_bytes())
    result=json.loads((study.OUT/'result.json').read_bytes())
    assert result['qualifies']
    pins=dict(parent['pins'])
    for f in [study.PLAN,Path(__file__).resolve(),Path(live.__file__).resolve(),
              ROOT/'benchmarks/v6_live_forks/controller.py', ROOT/'benchmarks/v5_deadline_reserve/player.py',
              *(study.OUT/s for s in ('policy.json','player.py','result.json','frozen.json')),
              *(ROOT/parent['model']).glob('*.npz')]:
        pins[str(f.relative_to(ROOT))]=study.digest(f)
    study.write(PLAN,dict(id=ID,pins=pins,seeds=[3457000001+2048*i for i in range(12)],
          orderSeed=3458100001,bootstrapSeed=3458100041,
          method='Prospective local full-game screen, two simultaneous games maximum under the shared compute lock. For each of 12 fresh seeds play both arms in both seats against the identical uninstrumented release-source v7 Mac binary. Same natural start, 180+2, real elapsed time, zero fixed-round override in both seats. Four games per block, balanced randomized order. Black has no policy entry but is run independently as a timing control. Referee and private-key replay after each game. Preserve all games, stop on infrastructure error or either-side forfeit; no retries.',
          diagnostic='Before games regrade every held-out first switch with independently reset Stockfish at depth 12 and depth 16. Report reply premium and sound-defense value at both depths. This sensitivity analysis cannot change enrollment, policy or strength gate.',
          gate='Screen requires >=15/24, strictly positive lower bound on overall points difference vs ordinary v7 in an opening-seed paired 95% bootstrap, >=4 games with an applied substitution and zero forfeits. Report W/D/L and colors. Qualification is development-only; 85% requires separate frozen full-game confirmation and independent replication.',
          opponent='submitted Fogitos v7 release-source Mac build',clock='180+2',fixedRounds=0))


def match(p,parent,table,control,seed,seat,arm):
    folder=OUT/f'{seed}-{seat}-{arm}'
    folder.mkdir()
    g=live.Game()
    with ExitStack() as scope:
        seats=[]
        for idx,color in enumerate(study.SIDES):
            args=SimpleNamespace(brain=str(ROOT/parent['brain']),engine=str(ROOT/parent['engine']),
                    seed=seed+1000000*idx,rounds=0,role='candidate',laboratory=False,policy_seat=color)
            use=idx==seat and arm=='candidate'
            bot=live.Seat(control if use else live.CONTROL,args,color[0])
            scope.callback(bot.close)
            seats.append(bot)
        outcome=live.play(g,seats)
    assert outcome
    live.log_game(folder,'game',g,outcome)
    if outcome['failedSide']:
        raise RuntimeError(f'Forfeit in {folder.name}: {outcome}')
    side=study.SIDES[seat]
    private_id=hashlib.sha256(('v7-opening-v1/'+side).encode()).digest()
    switches=[]
    board=study.referee.FowBoard()
    counts=Counter([study.referee.position_key(board)])
    sources=Counter()
    for i,row in enumerate(g.trace):
        mover=i%2
        mov=row['move']
        assert row['side']==study.SIDES[mover] and mov==g.frames[i+1]['move']
        assert study.referee.outcome(board,counts) is None
        assert mov in {m.uci() for m in study.referee.fow_moves(board)}
        sources[row['decisionSource']]+=1
        if mover==seat and arm=='candidate' and not switches and i//2<parent['turns']:
            before=g.frames[i-1]['move'] if i>=2 else '-'
            views=[f[side] for f in g.frames[max(0,i-1):i+1]]
            private_id=study.key(private_id,before,views)
            expected=table[side].get(private_id.hex(),{}).get(row.get('choice')) if row['decisionSource']=='search' else None
        else:
            expected=None
        if expected is not None:
            assert mov==expected and row['substitutionNative']==row['choice']!=mov
            switches.append(dict(ply=i+1,native=row['choice'],played=mov))
        else:
            assert 'substitutionNative' not in row
            assert row['decisionSource']!='search' or mov==row['choice']
        clocks=g.frames[i+1]['clocks']
        previous=g.frames[i]['clocks']
        assert abs(row['bank']-previous[mover])<.00002
        assert 0<clocks[mover]<=previous[mover]+2.001 and clocks[1-mover]==previous[1-mover]
        board.push(board.parse_uci(mov))
        counts[study.referee.position_key(board)]+=1
        assert g.frames[i+1]==study.referee.make_frame(board,clocks,mov)
    assert len(g.trace)==len(g.frames)-1
    assert study.referee.outcome(board,counts)==(outcome['result'],outcome['reason'])
    score=.5 if outcome['result']=='1/2-1/2' else int(outcome['result']==('1-0','0-1')[seat])
    row=dict(seed=seed,side=side,arm=arm,points=score,switches=switches,sources=sources,
             plies=len(g.trace),outcome=outcome,replay=study.digest(folder/'game.json.gz'))
    study.write(folder/'receipt.json',row)
    return row


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(study.digest(ROOT/f)==h for f,h in p['pins'].items())
    parent=json.loads(study.PLAN.read_bytes())
    table=json.loads((study.OUT/'policy.json').read_bytes())
    source=(study.OUT/'player.py').read_text()
    assert source==study.make_player(table,parent['turns'])
    OUT.mkdir(exist_ok=False)
    for depth in (12,16):
        with study.chess.engine.SimpleEngine.popen_uci([str(ROOT/parent['engine'])],timeout=30) as engine:
            engine.configure({'Threads':1,'Hash':16})
            grades=study.assess(study.Grader(engine,depth),parent,table)
            study.write(OUT/f'depth-{depth}.json',grades)
    env=scorer_env(ROOT,sys.executable)
    env.update(FOW_PRIOR_MODEL=str(ROOT/parent['model']),OPENBLAS_NUM_THREADS='1',
               OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    os.environ.update(env)
    control=make_controller(source)
    blocks=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for seed in p['seeds']:
            tasks=[(seat,arm) for seat in (0,1) for arm in ('ordinary','candidate')]
            random.Random(seed+p['orderSeed']).shuffle(tasks)
            futures=[pool.submit(match,p,parent,table,control,seed,seat,arm) for seat,arm in tasks]
            try:
                group=[job.result() for job in futures]
            except BaseException:
                for job in futures:
                    job.cancel()
                raise
            blocks.append(group)
            study.write(OUT/f'block-{seed}.json',group)
            print(f'Completed {len(blocks)} of {len(p["seeds"])} seed blocks',flush=True)
    diff=[sum(r['points']*(1 if r['arm']=='candidate' else -1) for r in g)/2 for g in blocks]
    rng=random.Random(p['bootstrapSeed'])
    boot=sorted(sum(rng.choices(diff,k=len(diff)))/len(diff) for _ in range(5000))
    arms={}
    for name in ('ordinary','candidate'):
        rows=[r for g in blocks for r in g if r['arm']==name]
        arms[name]=dict(points=sum(r['points'] for r in rows),wdl=[sum(r['points']==s for r in rows) for s in (1,.5,0)],
                  colors={s:sum(r['points'] for r in rows if r['side']==s) for s in study.SIDES},
                  switched=sum(bool(r['switches']) for r in rows),forfeits=0)
    a=arms['candidate']
    study.write(OUT/'result.json',dict(arms=arms,physicalGames=4*len(blocks),paired95=[boot[124],boot[4874]],
                qualifies=a['points']>=15 and a['switched']>=4 and boot[124]>0))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with study.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
