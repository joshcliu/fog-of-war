"""Measure opponent private-history aliasing in the actual native tree."""
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import random
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'.build/misty-macos-private-castling-v1/native'),str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import fow_rust
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

DESIGN=ROOT/'benchmarks/plans/opponent-root-memory-census-rc1.json'


def rust_function(source,name):
    start=source.index("fn "+name+"(")
    brace=source.index("{",start)
    depth=0
    for i in range(brace,len(source)):
        depth+=(source[i]=='{')-(source[i]=='}')
        if depth==0:
            return source[start:i+1]
    raise ValueError(name)


def inspect_turn(row,view,menu,side,seed):
    rand=random.Random(seed).getstate()[1]
    engine=fow_rust.EqEngine(list(rand[:-1]),rand[-1])
    engine.set_private_castling(True)
    merged=defaultdict(list)
    used=0
    skipped=0
    for fen in sorted(set(row['roots']),key=lambda f:hashlib.sha256(f.encode()).digest())[:16]:
        board=FowBoard(fen)
        if board.turn!=side or observation(board,side)!=view or {m.uci() for m in fow_moves(board)}!=menu:
            skipped+=1
            continue
        pre=observation(board,not side)
        root=engine.add_root_from_fen(fen)
        for fr,to,promo,cid,term,*_ in engine.expand_node(root,side):
            move=chess.Move(fr,to,promo or None)
            if term or move.uci() not in menu:
                continue
            board.push(move)
            if board.king(not side) is not None and not board.is_attacked_by(not side,board.king(side)) and board.halfmove_clock<100:
                post=observation(board,not side)
                legal=tuple(sorted(m.uci() for m in fow_moves(board)))
                if legal:
                    merged[(engine.node_infoset(cid),post,legal)].append((move.uci(),pre,fen))
            board.pop()
        used+=1
    counts=Counter(); example=None
    for (_,post,_),members in merged.items():
        before={item[1] for item in members}
        if len(before)<2:
            continue
        counts['splitGroups']+=1
        bymove=defaultdict(dict)
        for m,pre,fen in members:
            bymove[m][pre]=fen
        for m,pres in bymove.items():
            if len(pres)>1:
                counts['withinActionGroups']+=1
                if post in pres:
                    counts['withinActionMixedVisibility']+=1
                if example is None:
                    example=dict(action=m,after=post,before=list(pres)[:2],
                                 roots=[pres[k] for k in list(pres)[:2]],actualChoice=row['move'])
    return dict(ply=row['ply'],used=used,rejected=skipped,groups=len(merged),**counts,example=example)


def game_work(job):
    base,spec=job
    path=base/spec['id']/'game'
    assert read(path/'audit.json')['passed']
    frames=read(path/'replay.json')['frames']
    logs={r['ply']:r for r in map(json.loads,(path/'candidate.jsonl').read_text().splitlines())}
    side=spec['color']=='white'
    board=FowBoard()
    picked=set()
    turns=[]
    for frame,nxt in zip(frames,frames[1:]):
        ply=frame['ply']
        interval=next((i for i,(a,b) in enumerate(((12,31),(32,63),(64,95),(96,127),(128,159))) if a<=ply<=b),None)
        r=logs.get(ply)
        if interval is not None and interval not in picked and r and r['source']=='search' and len(set(r['roots']))>=8:
            picked.add(interval)
            # The historical private menu is reconstructed from own observed prefix, with the
            # official board independently checking it in the already closed match audit.
            from uniform_random import ObservationTracker,candidates
            tr=ObservationTracker(side)
            for j in range(ply+1):
                tr.observe(frames[j][spec['color']])
                if j<ply and j%2==(0 if side else 1):tr.record_move(chess.Move.from_uci(frames[j+1]['move']))
            view=frame[spec['color']]
            _,actions=candidates(view,side,tr.rights,tr.previous)
            menu={m.uci() for m in actions}
            assert menu=={m.uci() for m in fow_moves(board)}
            turns.append(inspect_turn(r,view,menu,side,spec['seed']))
        board.push_uci(nxt['move'])
    return dict(id=spec['id'],op=spec['opponent'],turns=turns)


def main():
    plan=read(DESIGN)
    tree='sources/misty/fow_rust/src/lib.rs'
    with zipfile.ZipFile(ROOT/'dist/fogitos-v5.zip') as src:
        frozen=src.read(tree).decode()
    mac=(ROOT/'.build/misty-macos-private-castling-v1/source/fow_rust/src/lib.rs').read_text()
    names=('expand_node','add_root_from_fen','private_castling_hist','obs_key_core_for_color','visible_squares_from_setup',
           'intern_infoset','roll_hist','node_infoset','hash_obs_key')
    assert all(rust_function(mac,n)==rust_function(frozen,n) for n in names)
    base=ROOT/plan['source']
    jobs=[(base,g) for g in read(base/'protocol.json')['games'] if g['stage']=='population']
    with ProcessPoolExecutor(8) as pool:
        games=list(pool.map(game_work,jobs))
    totals={}
    for op in sorted({g['op'] for g in games}):
        selected=[g for g in games if g['op']==op]
        rows=[r for g in selected for r in g['turns']]
        totals[op]=dict(games=len(selected),turns=len(rows),roots=sum(r['used'] for r in rows),
                        excluded=sum(r['rejected'] for r in rows),
                        splitTurns=sum(bool(r.get('withinActionGroups')) for r in rows),
                        splitGames=sum(any(r.get('withinActionGroups') for r in g['turns']) for g in selected),
                        mixedVisibilityTurns=sum(bool(r.get('withinActionMixedVisibility')) for r in rows))
    passed=sum(x['splitTurns'] for x in totals.values())>=10 and all(x['splitGames']>=5 and x['mixedVisibilityTurns']>0 for x in totals.values())
    result=dict(totals=totals,passed=passed,privateHistorySourceCheck=names,sourceHashes=dict(protocol=sha(DESIGN),
                roster=sha(base/'protocol.json'),macExtension=sha(next(Path(fow_rust.__file__).parent.glob('*.so')))),records=games)
    save(ROOT/'results/opponent-root-memory-census-rc1.json',result)
    print(json.dumps(totals),passed)


if __name__=='__main__':
    with compute_slot("measure native opponent information sets against private view history"):
        main()
