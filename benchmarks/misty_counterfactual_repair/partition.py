"""Bounded structural inspection of information-set action mismatches.

Uses recorded private root samples, no referee positions or new policy choices.
All generated FENs are hypothetical descendants of those private samples.
"""
import argparse
from collections import deque
from datetime import datetime,timezone
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def export(plan,out):
    files=[]
    for i,case in enumerate(plan['cases']):
        if 'telemetry' in case:
            rows=[json.loads(x) for x in (ROOT/case['telemetry']).read_text().splitlines()]
            row=next(x for x in rows if x['ply']==case['ply'])
            roots=row['roots']
        else:roots=read(ROOT/case['feature'])['roots']
        path=out/f'private-{i}.json';save(path,dict(id=case['id'],roots=roots,seed=case['seed']))
        files.append(dict(path=str(path),sha256=sha(path)))
    save(out/'private-manifest.json',files)


def canonical(board,key):
    import chess
    a=key&63;b=(key>>6)&63;p=(key>>12)&15
    if board.piece_type_at(a)==chess.KING and a in (4,60) and b in (a-4,a+3):b=a-2 if b<a else a+2
    return chess.Move(a,b,p or None).uci()


def probe(plan,index,out):
    import chess
    import fow_rust
    from referee import FowBoard,observation,fow_moves
    item=read(ROOT/plan['output']/'private-manifest.json')[index]
    assert sha(item['path'])==item['sha256'];data=read(item['path'])
    state=random.Random(data['seed']).getstate()[1]
    eng=fow_rust.EqEngine(list(state[:624]),state[624])
    root_ids=[eng.add_root_from_fen(fen) for fen in data['roots']]
    q=deque((r,0) for r in root_ids);seen={};conflicts=[];expanded=0;cap=False
    def describe(n,keys,depth):
        fen=eng.node_fen(n);b=FowBoard(fen)
        native=sorted(canonical(b,k) for k in keys);legal=sorted(m.uci() for m in fow_moves(b))
        return dict(node=n,depth=depth,fen=fen,white=b.turn,infoset=eng.node_infoset(n),
            keys=sorted(keys),moves=native,refereeMoves=legal,ruleSetsAgree=native==legal,
            observation=observation(b,b.turn),ownCastling=''.join(c for c in fen.split()[2] if c.isupper()==b.turn and c!='-'),
            ep=fen.split()[3],ownPieces=sorted((sq,p.symbol()) for sq,p in b.piece_map().items() if p.color==b.turn))
    while q:
        n,depth=q.popleft()
        if depth>=plan['depth']:continue
        b=chess.Board(eng.node_fen(n))
        if b.king(True) is None or b.king(False) is None:continue
        if eng.tree_kluss_sizes()[0]+256>plan['maxNodes']:cap=True;break
        eng.expand_node(n,data['roots'][0].split()[1]=='w');keys,children=eng.node_children(n);expanded+=1
        if not keys:continue
        info=eng.node_infoset(n);record=describe(n,keys,depth)
        if info not in seen:seen[info]=record
        elif seen[info]['keys']!=record['keys'] or seen[info]['white']!=record['white']:
            previous=seen[info]
            conflicts.append(dict(first=previous,second=record,
                added=sorted(set(record['moves'])-set(previous['moves'])),
                removed=sorted(set(previous['moves'])-set(record['moves'])),
                sameObservation=previous['observation']==record['observation'],
                sameOwnPieces=previous['ownPieces']==record['ownPieces'],
                sameOwnCastling=previous['ownCastling']==record['ownCastling'],
                sameEp=previous['ep']==record['ep']))
            if len(conflicts)>=plan['maxConflicts']:break
        q.extend((child,depth+1) for child in children)
    return dict(passed=True,id=data['id'],seed=data['seed'],expanded=expanded,
        nodes=eng.tree_kluss_sizes()[0],capReached=cap,remainingQueue=len(q),conflicts=conflicts,
        hypotheticalPrivateDescendantsOnly=True,newGames=0,newPolicyDecisions=0,
        nativePath=fow_rust.fow_rust.__file__)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        save(a.output/'result.json',probe(plan,a.index,a.output));return
    assert read(ROOT/plan['failedProgress'])['status']=='failed; preserve evidence'
    with locked_job(a.plan) as job:
        export(plan,job.out);results=[]
        for i in range(len(plan['cases'])):
            folder=job.run(f'partition-{i}',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--index',i,'--output',job.out/f'partition-{i}'],plan['processSeconds'])
            result=read(folder/'result.json');assert result['passed'];results.append(result)
        n=sum(len(r['conflicts']) for r in results)
        save(job.out/'gate.json',dict(passed=True,hypothesisSupported=n>0,conflicts=n,results=results,
            sourcePins=len(plan['hashes']),completedAt=datetime.now(timezone.utc).isoformat(),
            limitations='Structural examples from private samples, not reproduction of the exact failed search or a policy repair.',
            newGames=0,strengthEvidence=False,goalComplete=False,next='Inspect mismatched legal actions and observations before any correction or new games.'))


if __name__=='__main__':main()
