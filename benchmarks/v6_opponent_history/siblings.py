"""Find distinct hypothetical positions that require a shared opponent response."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha


def advance(board, repetitions, move):
    after=board.copy(stack=False)
    after.push(move)
    counts=repetitions.copy()
    counts[referee.position_key(after)]+=1
    if referee.outcome(after,counts) is not None:
        return None
    return after,counts


def inputs(case):
    dest=ROOT/case["game"]
    side=case["side"]
    replay=dest/"replay.json.gz"
    trace=dest/(side+".jsonl.gz")
    assert sha(replay)==case["replay"] and sha(trace)==case["trace"]
    with gzip.open(replay,"rt") as stream:
        frames=json.load(stream)["frames"]
    end=2*(case["decision"]-1)+int(side=="black")
    # Only this player's own observations and played actions cross the input boundary.
    views=[frame[side] for frame in frames[:end+1]]
    moves={i:frames[i+1]["move"] for i in range(end+1) if i%2==int(side=="black")}
    return views,moves


def private_paths(views, own, white, cap, rng):
    start=referee.FowBoard()
    assert views[0]==referee.observation(start,white)
    beam=[(start,Counter({referee.position_key(start):1}),())]
    for ply,view in enumerate(views[1:]):
        selected=[]
        count=0
        for board,counts,path in beam:
            for move in referee.fow_moves(board):
                uci=move.uci()
                if ply in own and uci!=own[ply]:
                    continue
                child=advance(board,counts,move)
                if child is None or referee.observation(child[0],white)!=view:
                    continue
                count+=1
                idx=count-1 if count<=cap else rng.randrange(count)
                if idx<cap:
                    item=(*child,path+(uci,))
                    if idx<len(selected):selected[idx]=item
                    else:selected.append(item)
        beam=selected
    return [path for _,_,path in beam]


def path_record(path):
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    records={side:[referee.observation(board,side)] for side in (False,True)}
    for uci in path:
        move=board.parse_uci(uci)
        if move not in referee.fow_moves(board):
            return None
        records[board.turn].append("move "+uci)
        child=advance(board,counts,move)
        if child is None:return None
        board,counts=child
        for side in records:records[side].append(referee.observation(board,side))
    return board,counts,records


def study(case,cap,seed):
    white=case["side"]=="white"
    views,own=inputs(case)
    decision=len(views)-1
    chosen=own[decision]
    histories=private_paths(views,own,white,cap,random.Random(seed))
    counts=Counter()
    examples={}
    for path in histories:
        assert all(path[i]==a for i,a in own.items() if i<decision)
        initial=path_record(path)
        assert [o for o in initial[2][white] if not o.startswith("move ")]==views
        reference=path_record((*path,chosen))
        if reference is None:continue
        before,reps,_=path_record(path[:-2])
        assert before.turn==white
        counts["liveRoots"]+=1
        for move in referee.fow_moves(before):
            if move.uci()==path[-2]:continue
            # The shared prefix already has identical opponent memories in both branches.
            after=advance(before,reps,move)
            if after is None:continue
            alt_views=[referee.observation(after[0],not white)]
            for uci in (path[-1],chosen):
                board,repetitions=after
                moves={m.uci():m for m in referee.fow_moves(board)}
                if uci not in moves:break
                after=advance(board,repetitions,moves[uci])
                if after is None:break
                alt_views.append(referee.observation(after[0],not white))
            if len(alt_views)!=3:continue
            if after[0].fen(en_passant="fen")==reference[0].fen(en_passant="fen"):continue
            original_views=[o for o in reference[2][not white] if not o.startswith("move ")][-3:]
            if original_views[-1]!=alt_views[-1]:continue
            kind="wholeHistory" if alt_views==original_views else "currentViewOnly"
            counts[kind]+=1
            if kind not in examples:
                other=(*path[:-2],move.uci(),path[-1],chosen)
                check=path_record(other)
                assert (check[2][not white]==reference[2][not white])==(kind=="wholeHistory")
                assert check[2][not white][-1]==reference[2][not white][-1]
                assert check[2][white]!=reference[2][white]
                assert check[0].fen(en_passant="fen")!=reference[0].fen(en_passant="fen")
                assert sorted(m.uci() for m in referee.fow_moves(check[0]))==sorted(m.uci() for m in referee.fow_moves(reference[0]))
                examples[kind]=dict(path=[*path,chosen],other=other)
    return dict(game=Path(case["game"]).name,side=case["side"],turn=case["decision"],historyCount=len(histories),
                sampledCounts=dict(counts),examples=examples)


if __name__=="__main__":
    path=ROOT/"benchmarks/plans/local-v6-opponent-history-siblings-2026-11-21.json"
    plan=json.loads(path.read_bytes());out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        if out.exists():raise FileExistsError(out)
        start=time.monotonic()
        rows=[study(case,plan["particles"],2127521001+i) for i,case in enumerate(plan["cases"])]
        covered=Counter(r["side"] for r in rows if "wholeHistory" in r["examples"])
        result=dict(cases=rows,covered=dict(covered),empty=sum(not r["historyCount"] for r in rows),
                    sameCurrentDifferentHistory=sum("currentViewOnly" in r["examples"] for r in rows),
                    qualifies=sum(covered.values())>=8 and min(covered[s] for s in ("white","black"))>=3,
                    seconds=time.monotonic()-start,code=sha(Path(__file__)),plan=sha(path))
        save(out,result)
        print({k:v for k,v in result.items() if k!="cases"})
