"""Bridge-inspired audit of which future moves a FoW player can distinguish."""
from collections import Counter, defaultdict
import itertools
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot

VALUES={'p':1,'n':3,'b':3,'r':5,'q':9,'k':100}


def capture_choice(view, legal):
    def rank(move):
        target=view[chess.parse_square(move[2:4])]
        assert target!='?'
        return VALUES.get(target.lower(),0)+(VALUES[move[4]]-1 if len(move)==5 else 0)
    return max(sorted(legal),key=rank)


def material(board, side):
    return sum((1 if p.color==side else -1)*VALUES[p.symbol().lower()] for p in board.piece_map().values())


def terminal(board,side):
    result=outcome(board,Counter())
    if result is None:
        return None
    if result[0]=='1/2-1/2':
        return 0.
    return 1. if (result[0]=='1-0')==side else -1.


def branches(roots,view,legal,move):
    records=[]
    for fen in roots:
        b=FowBoard(fen)
        side=b.turn
        assert observation(b,side)==view and sorted(m.uci() for m in fow_moves(b))==legal
        initial=material(b,side)
        b.push_uci(move)
        value=terminal(b,side)
        if value is not None:
            records.append((None,value))
            continue
        intermediate=observation(b,side)
        reply=capture_choice(observation(b,not side),[m.uci() for m in fow_moves(b)])
        b.push_uci(reply)
        value=terminal(b,side)
        if value is not None:
            records.append((None,value))
            continue
        after=observation(b,side)
        options=tuple(sorted(m.uci() for m in fow_moves(b)))
        outcomes={}
        for action in options:
            b.push_uci(action)
            value=terminal(b,side)
            if value is None:
                value=max(-15,min(15,material(b,side)-initial))/100.
            outcomes[action]=value
            b.pop()
        records.append(((intermediate,after,options),outcomes))
    return records


def evaluate(records):
    fixed=sum(v for key,v in records if key is None)
    groups=defaultdict(list)
    for key,v in records:
        if key is not None:
            groups[key].append(v)
    n=len(records)
    informed=(fixed+sum(max(sum(v[a] for v in rows) for a in key[2]) for key,rows in groups.items()))/n
    oracle=(fixed+sum(max(v.values()) for rows in groups.values() for v in rows))/n
    menu={a for key in groups for a in key[2]}
    overrides={None:fixed,**{a:fixed for a in menu}}
    for key,rows in groups.items():
        fallback=capture_choice(key[1],key[2])
        for action in overrides:
            move=action if action in key[2] else fallback
            overrides[action]+=sum(r[move] for r in rows)
    pooled=max(overrides.values())/n
    assert pooled<=informed+1e-10 and informed<=oracle+1e-10
    return dict(restricted=pooled,private=informed,clairvoyant=oracle,
                privateGroups=len(groups),sharedGroups=sum(len(v)>1 for v in groups.values()),
                unresolvedWorlds=sum(len(v) for v in groups.values() if len(v)>1),
                continuedWorlds=sum(map(len,groups.values())))


def main():
    path=ROOT/'benchmarks/plans/local-private-reply-value-2026-11-14.json'
    p=read(path)
    src=ROOT/p['corpus']
    specs=[s for s in read(src/'protocol.json')['games'] if s['split']=='train' and s['opponent']=='selfplay']
    rng=random.Random(2111441110)
    rng.shuffle(specs)
    rows=[]
    rejected=Counter()
    for s in specs:
        folder=src/f"game-{s['index']:04d}"
        stream_path=folder/'white-private.json'
        stream=read(stream_path)
        assert sha(stream_path)==read(folder/'result.json')['files'][stream_path.name]
        rpc=folder/'white/private-rpc.jsonl'
        with rpc.open() as f:
            for item in map(json.loads,f):
                r=item['value']
                if item['direction']!='output' or 'row' not in r or r['ply']<40:
                    continue
                n=r['ply']
                d=stream['decisions'][str(n)]
                roots=sorted(set(r['row']['roots']))
                if d['source']!='search' or len(roots)<8 or len(d['legal'])<2:
                    rejected['source/size/menu']+=1
                    continue
                view=stream['observations'][n]
                moves=[d['move'],capture_choice(view,d['legal'])]
                if moves[0]==moves[1]:
                    rejected['same first move']+=1
                    continue
                worlds=rng.sample(roots,8)
                values={a:evaluate(branches(worlds,view,sorted(d['legal']),a)) for a in moves}
                rows.append(dict(game=s['index'],ply=n,roots=worlds,submitted=moves[0],challenger=moves[1],
                                 inputs={stream_path.name:sha(stream_path),rpc.name:sha(rpc)},values=values))
                break
            else:
                rejected['parents with no eligible decision']+=1
        if len(rows)==16:
            break
    assert len(rows)==16
    vs=[d for r in rows for d in r['values'].values()]
    summary=dict(parents=len(rows),actions=len(vs),worldsPerAction=8,
        withUsefulPrivateBranching=sum(v['private']>v['restricted']+1e-9 for v in vs),
        withClairvoyanceGap=sum(v['clairvoyant']>v['private']+1e-9 for v in vs),
        withAmbiguity=sum(v['sharedGroups']>0 for v in vs),
        meanPrivateBranchingGain=sum(v['private']-v['restricted'] for v in vs)/len(vs),
        meanOracleOptimism=sum(v['clairvoyant']-v['private'] for v in vs)/len(vs))
    save(ROOT/'results/private-reply-value-development-2026-11-14.json',dict(protocol=sha(path),source=sha(Path(__file__)),
         exclusions=rejected,summary=summary,rows=rows))
    print(json.dumps(summary))


if __name__=='__main__':
    with compute_slot('private-reply-value-training-diagnostic'):
        main()
