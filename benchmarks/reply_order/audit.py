"""After actor outputs are sealed, score native evaluations against actual replies."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.belief_value.data import read,sha

MODES=('native','uniform','learned')


def target(g,c):
    b=FowBoard()
    for n,frame in enumerate(g['frames'][:c['ply']+2]):
        assert frame['ply']==n
        assert frame['white']==observation(b,True) and frame['black']==observation(b,False)
        move=g['frames'][n+1]['move']
        assert chess.Move.from_uci(move) in fow_moves(b)
        b.push_uci(move)
    return [g['frames'][n]['move'] for n in (c['ply']+1,c['ply']+2)]


def marks(result,private,actions,limit):
    parents={}
    for key,fen in result['roots'].items():
        b=FowBoard(fen)
        assert observation(b,b.turn)==private['observations'][-1]
        assert chess.Move.from_uci(actions[0]) in fow_moves(b)
        b.push_uci(actions[0])
        menus={m.uci() for m in fow_moves(b)}
        king=b.king(not b.turn)
        captures={m for m in menus if chess.Move.from_uci(m).to_square==king}
        parents[int(key)]=(menus,captures)
    represented={k for k,(menu,_) in parents.items() if actions[1] in menu}
    first=set()
    deep=set()
    terminal=set()
    last=0
    for step,rid,path,count in result['trace']:
        assert last<step<=result['completed'] and rid in parents and count>0
        last=step
        if step>limit or not path or path[0]!=actions[0]:
            continue
        menu,captures=parents[rid]
        if len(path)==1:
            assert len(menu)==count
            first.add(rid)
            if actions[1] in captures:
                terminal.add(rid)
        elif path==actions:
            assert rid in first and actions[1] in menu
            deep.add(rid)
    return dict(represented=len(represented),roots=len(parents),first=len(represented&first),
                deep=len(deep|terminal),terminal=len(terminal),
                exactKingOptions=sum(len(parents[r][1]) for r in first))


def analyze(folder):
    p=read(folder/'protocol.json')
    jobs=read(folder/'observed-jobs.json')
    assert len(jobs)==3*len(p['cases'])
    seals={(r['game'],r['mode']):r['sha256'] for r in jobs}
    assert len(seals)==len(jobs)
    totals={m:Counter() for m in MODES}
    rows=[]
    for c in p['cases']:
        f=folder/c['id']
        outputs={}
        for mode in MODES:
            path=f/(mode+'.json')
            assert sha(path)==seals[c['id'],mode]
            outputs[mode]=read(path)
        priv=read(f/'private.json')
        g=read(ROOT/c['path'])
        assert sha(ROOT/c['path'])==c['sha256']
        actions=target(g,c)
        entry=dict(id=c['id'],side=c['side'],ply=c['ply'],actions=actions,
                   statuses={m:v['status'] for m,v in outputs.items()})
        rows.append(entry)
        if any(v['status']!='played' for v in outputs.values()):
            continue
        if not all(v['roots']==outputs['native']['roots'] and v['digest']==outputs['native']['digest'] for v in outputs.values()):
            entry['unmatchedRoots']=True
            continue
        common=min(v['completed'] for v in outputs.values())
        entry['common']=common
        for m,v in outputs.items():
            assert v['seconds']<=v['budget']+.35 and v['uci']['hardKills']==v['uci']['restarts']==0
            q=marks(v,priv,actions,common)
            full=marks(v,priv,actions,v['completed'])
            entry[m]=dict(common=q,full=full,seconds=v['seconds'],source=v['source'],iterations=v['iterations'],
                          interventions=len(v['interventions']),changes=sum(a!=b for _,_,a,b,_ in v['interventions']))
            if not q['represented']:
                continue
            t=totals[m]
            t['represented']+=1
            t['deepFamilies']+=bool(q['deep'])
            t['firstFamilies']+=bool(q['first'])
            t['allDeepFamilies']+=bool(full['deep'])
            t['deepWorlds']+=q['deep']
            t['firstWorlds']+=q['first']
            t['exactKingOptions']+=q['exactKingOptions']
            t['allEligibleWorlds']+=q['represented']
            t['eligibleSelections']+=v['eligible']
            t['interventions']+=len(v['interventions'])
            t['changes']+=entry[m]['changes']
            t['familiesChanged']+=bool(entry[m]['changes'])
    l=totals['learned']
    gate=(l['represented']>=24 and l['familiesChanged']>=6 and
          all(l['deepFamilies']>=totals[m]['deepFamilies']+3 and l['allDeepFamilies']>totals[m]['allDeepFamilies']
              and l['exactKingOptions']>=totals[m]['exactKingOptions'] for m in ('uniform','native'))
          and all('restore timeout' not in r['statuses'].values() for r in rows))
    return dict(cases=len(rows),jobs=len(jobs),totals=totals,rows=rows,qualified=bool(gate))
