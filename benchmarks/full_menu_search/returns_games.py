"""Play and independently replay the preregistered full-menu actor tournament locally."""
from collections import Counter
from pathlib import Path
import json
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import run_match
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save,sha


def tournament(path):
    plan=read(path)
    fit=ROOT/plan['output']
    gate=read(fit/'qualification.json')
    assert gate['passes'] and gate['portableParity']
    model=fit/'returns.json'
    prior=ROOT/plan['base']
    assert sha(model)==gate['modelSha256'] and sha(prior)==gate['priorSha256']
    bot=Path(__file__).with_name('returns_bot.py').resolve()
    baseline=ROOT/'vendor/mit-starter/baseline.py'
    out=fit/'competition'
    out.mkdir(exist_ok=False)
    files=[path,model,prior,bot,baseline,Path(__file__),ROOT/'research/private_action_returns.py',
           ROOT/'research/full_menu_player.py',ROOT/'vendor/mit-starter/referee.py',ROOT/'vendor/mit-starter/uniform_random.py']
    pins={str(p.relative_to(ROOT)):sha(p) for p in files}
    games=[dict(mode=m,opponent=o,seed=start+i,side=s) for m in ('prior','direct','factored')
           for o,start in [('capture',155630001),('stochastic',155631001)] for i in range(12) for s in ('white','black')]
    random.Random(plan['seed']).shuffle(games)
    save(out/'schedule.json',dict(games=games,pins=pins))
    def play(index,lane):
        g=games[index]
        folder=out/f"game-{index:03d}"
        folder.mkdir(exist_ok=False)
        def cmd(mode,seed,file):
            return [sys.executable,'-B',str(bot),'--prior',str(prior),'--returns',str(model),'--mode',mode,
                    '--seed',str(seed),'--metrics',str(folder/file)]
        challenger=cmd(g['mode'],g['seed'],'actor.jsonl')
        opponent_seed=g['seed']+1000000
        opponent=([sys.executable,'-B',str(baseline),'--seed',str(opponent_seed)] if g['opponent']=='capture'
                  else cmd('stochastic',opponent_seed,'opponent.jsonl'))
        cmds=[challenger,opponent]
        if g['side']=='black':
            cmds.reverse()
        started=time.monotonic()
        names=[g['mode'],g['opponent']] if g['side']=='white' else [g['opponent'],g['mode']]
        replay=run_match(*cmds,base=180,increment=2,max_plies=800,match_id=folder.name,white_name=names[0],black_name=names[1])
        save(folder/'replay.json',replay)
        pts=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if g['side']=='white' else '0-1'))
        row=dict(**g,index=index,points=pts,result=replay['result'],reason=replay['reason'],
                 failedSide=replay.get('failedSide'),plies=len(replay['frames'])-1,seconds=time.monotonic()-started)
        save(folder/'outcome.json',row)
        assert replay['result']!='*' and not row['failedSide'] and row['reason']!='Move limit reached'
        replay_truth(replay,dict(base=180,increment=2,maxPlies=800))
        seats=[(g['side'],'actor.jsonl')]
        if g['opponent']=='stochastic':
            seats.append(('white' if g['side']=='black' else 'black','opponent.jsonl'))
        for side,file in seats:
            rows=[json.loads(l) for l in (folder/file).read_text().splitlines()]
            seat=int(side=='black')
            frames=replay['frames']
            assert [r['ply'] for r in rows]==list(range(seat,len(frames)-1,2))
            for r in rows:
                assert r['move']==frames[r['ply']+1]['move']
                assert abs(r['clock']-frames[r['ply']]['clocks'][seat])<.0011
        save(folder/'audit.json',dict(replayed=True,privateActions=True))
        return dict(index=index,ok=True)
    rows=schedule(list(range(len(games))),list(range(4)),play,lambda row: print(row,flush=True) if not row['ok'] else None)
    save(out/'attempts.json',rows)
    assert len(rows)==len(games) and all(x['ok'] for x in rows),'Worker failure, preserve every started game'
    table={}
    outcomes=[read(out/f'game-{i:03d}'/'outcome.json') for i in range(len(games))]
    for m in ('prior','direct','factored'):
        table[m]={}
        for o in ('capture','stochastic'):
            rr=[r for r in outcomes if r['mode']==m and r['opponent']==o]
            table[m][o]=dict(points=sum(r['points'] for r in rr),games=len(rr),reasons=dict(Counter(r['reason'] for r in rr)))
    totals={m:sum(cell['points'] for cell in t.values()) for m,t in table.items()}
    passes=all(x['points']>=15 for x in table['factored'].values()) and totals['factored']>max(totals['prior'],totals['direct'])
    assert pins=={str(p.relative_to(ROOT)):sha(p) for p in files}
    receipt=dict(scores=table,plies=sum(r['plies'] for r in outcomes),failures=0,games=len(outcomes),passes=passes)
    save(out/'review.json',receipt);print(json.dumps(receipt),flush=True)


if __name__=='__main__':
    with compute_slot('paired private returns policy qualification games'):
        tournament(Path(sys.argv[1]).resolve())
