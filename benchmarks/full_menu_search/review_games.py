"""Reconcile closed normal-clock decisions with the referee and prospective private actors."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.private_action_returns import History,Returns
from research.full_menu_player import Player


def inspect(game,prior,model):
    s=read(game/'summary.json')
    assert read(game/'audit.json')['passed'] and s['stage']=='population' and s['failure'] is None
    rec=read(game/'replay.json')
    frames=rec['frames']
    assert s['result']==rec['result'] and s['plies']==len(frames)-1
    rows=[json.loads(l) for l in (game/'candidate.jsonl').read_text().splitlines()]
    seat=s['color']
    us=seat=='white'
    h=History(us)
    b=FowBoard()
    counts=Counter()
    fatal=None
    turns=[]
    for ply,frame in enumerate(frames[:-1]):
        text=frame[seat]
        assert text==observation(b,us)
        h.observe(text)
        next_move=chess.Move.from_uci(frames[ply+1]['move'])
        if b.turn==us:
            row=rows[len(turns)]
            assert row['ply']==ply and row['move']==next_move.uci()
            legal=h.tracker.legal_moves()
            menu=h.menu(legal,prior)
            indexes=model.choices(menu)
            choices={k:legal[i] for k,i in indexes.items()}
            g=row.get('kingGuard') or {}
            sample=g.get('counts') or {}
            rates={m:sample[m.uci()][1]/sample[m.uci()][0] for m in legal
                   if m.uci() in sample and sample[m.uci()][0]>0}
            covered=g.get('completed') and len(rates)==len(legal)
            if covered:
                pick=min(legal,key=lambda m:(rates[m],m!=next_move,-(g.get('values') or {}).get(m.uci(),-2),m.uci()))
                choices['leastSampledRisk']=pick
            choices['played']=next_move
            # These alternative choices are now sealed; referee labels follow.
            physical={}
            for move in legal:
                b.push(move)
                physical[move]=bool(b.attackers(b.turn,b.king(us)))
                b.pop()
            actual=physical[next_move]
            work=row.get('fullMenuSearch',{})
            detail=dict(ply=ply,worlds=row['currentWorlds'],source=row['source'],roots=len(row['roots']),
                        iterations=row['iterations'],nodes=row['treeNodes'],seconds=row['decisionSeconds'],
                        ordered=work.get('orderedNodes',0),draws=work.get('priorityDraws',0),
                        changed=work.get('changedLeaves',0),completeScan=bool(covered),
                        decisions={k:v.uci() for k,v in choices.items()},exposed={k:physical[v] for k,v in choices.items()})
            if actual:
                b.push(next_move)
                attacks=[dict(piece=b.piece_at(i).symbol(),square=chess.square_name(i),seen=text[i]!='?')
                         for i in b.attackers(b.turn,b.king(us))]
                b.pop()
                assert ply==len(frames)-2 and s['score']==0 and s['reason']=='King capturable'
                finite=rates.get(next_move)
                minrisk=min(rates.values()) if covered else None
                fatal=dict(**detail,move=next_move.uci(),attackers=attacks,playedRisk=finite,leastRisk=minrisk,
                           someSafeMove=not all(physical.values()),menuSize=len(legal),
                           safeOptions=[m.uci() for m in legal if not physical[m]])
            turns.append(detail)
            h.tracker.record_move(next_move)
        b.push(next_move)
    assert len(turns)==len(rows)
    return dict(summary=s,turns=turns,fatal=fatal,sha256={n:sha(game/n) for n in ('candidate.jsonl','summary.json','audit.json','replay.json')})


def aggregate(games):
    out={}
    for mode in ('all','native','ordering','value','both'):
        group=[g for g in games if mode=='all' or g['summary']['mode']==mode]
        turns=[r for g in group for r in g['turns']]
        deaths=[g['fatal'] for g in group if g['fatal'] is not None]
        arms={}
        for name in ('prior','direct','factored','leastSampledRisk'):
            eligible=[r for r in turns if name in r['exposed']]
            arms[name]=dict(evaluable=len(eligible),
                avoids=sum(r['exposed']['played'] and not r['exposed'][name] for r in eligible),
                introduces=sum(not r['exposed']['played'] and r['exposed'][name] for r in eligible),
                altered=sum(r['decisions'][name]!=r['decisions']['played'] for r in eligible))
        work=[r for r in turns if r['source']=='search']
        def median(k):
            return float(np.median([r[k] for r in work])) if work else None
        score={}
        for op in ('fogitos','misty-resolve'):
            s=[g['summary'] for g in group if g['summary']['opponent']==op]
            score[op]=dict(games=len(s),points=sum(r['score'] for r in s),wins=sum(r['score']==1 for r in s),draws=sum(r['score']==.5 for r in s))
        out[mode]=dict(games=len(group),score=score,turns=len(turns),emptyTurns=sum(r['worlds']==0 for r in turns),
             gamesEverEmpty=sum(any(r['worlds']==0 for r in g['turns']) for g in group),
             terminalKingLosses=len(deaths),emptyFatal=sum(r['worlds']==0 for r in deaths),
             liveFatal=sum(r['worlds']>0 for r in deaths),avoidableFatal=sum(r['someSafeMove'] for r in deaths),
             warnedFatal=sum((r['playedRisk'] or 0)>0 for r in deaths),
             noWarningWithCompleteScan=sum(r['completeScan'] and r['playedRisk']==0 for r in deaths),
             warnedAndLowerExists=sum(r['completeScan'] and r['playedRisk']>r['leastRisk'] for r in deaths),
             medianSearchNodes=median('nodes'),medianIterations=median('iterations'),medianSearchSeconds=median('seconds'),
             alternatives=arms)
    return out


def main():
    folder=ROOT/'results/sketch5-full-menu-search-games-2026-11-16-v1'
    plan=read(folder/'protocol.json')
    actor_plan=read(ROOT/'benchmarks/plans/private-action-returns-2026-11-16-v1.json')
    prior=Player(ROOT/actor_plan['base'])
    model=Returns(ROOT/actor_plan['output']/'returns.json')
    # Use only games whose terminal result and full wire audit are both present.
    games=[f.parent for f in sorted(folder.glob('population-*/game/audit.json'))]
    names=[p.parent.name for p in games]
    assert games and set(names)<={s['id'] for s in plan['games'] if s['stage']=='population'}
    digest=hashlib.sha256(json.dumps(names).encode()).hexdigest()[:10]
    out=ROOT/actor_plan['output']/('solver-audit-'+str(len(games))+'-'+digest)
    if (out/'review.json').exists():
        print(out);return
    out.mkdir(exist_ok=False)
    all_games=[inspect(g,prior,model) for g in games]
    save(out/'positions.json',all_games)
    review=aggregate(all_games)
    save(out/'review.json',dict(completedGames=len(games),complete=len(games)==192,byMode=review,
         fit=sha(ROOT/actor_plan['output']/'returns.json'),player=sha(ROOT/actor_plan['base']),source=sha(Path(__file__)),
         outcomes=sha(out/'positions.json')))
    print(out,review['all'],flush=True)


if __name__=='__main__':
    with compute_slot('replay closed normal-clock search games and label sealed private choices'):
        main()
