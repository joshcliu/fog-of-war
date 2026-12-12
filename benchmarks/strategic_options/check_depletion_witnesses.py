"""Compare deep-first and breadth-first recovery from the same saved private board panel."""
from collections import Counter,deque
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import json
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def witness(roots,views,own,side,depth_first,seconds):
    start=monotonic()
    deadline=start+seconds
    frontier=deque((fen,(),(position_key(FowBoard(fen)),)) for fen in roots)
    steps=0
    while frontier and monotonic()<deadline:
        fen,path,history=frontier.popleft()
        board=FowBoard(fen);i=len(path)
        if outcome(board,Counter(history)) is not None:continue
        if i==len(views)-1:
            return dict(status="witness",fen=fen,root=path[0][0],moves=[m for _,m in path],tested=steps,seconds=monotonic()-start)
        moves=sorted(fow_moves(board),key=lambda m:m.uci())
        if board.turn==side:
            moves=[m for m in moves if m.uci()==own[i]]
        children=[]
        for m in moves:
            if monotonic()>=deadline:break
            steps+=1
            board.push(m)
            if observation(board,side)==views[i+1]:
                root=path[0][0] if path else fen
                children.append((board.fen(en_passant="fen"),path+((root,m.uci()),),history+(position_key(board),)))
            board.pop()
        if depth_first:
            frontier.extendleft(reversed(children))
        else:
            frontier.extend(children)
    return dict(status="deadline" if monotonic()>=deadline else "no compatible suffix",tested=steps,seconds=monotonic()-start)


def run():
    cohort=ROOT/"results/sketch5-residual-clock-origins-2026-11-17-v1"
    out=ROOT/"results/local-residual-depletion-witnesses-2026-11-17-v1"
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",dict(source=sha(cohort/"review.json"),diagnosticOnly=True,examinedSourceBeforeDesign=True,
       rule="Every normal-clock zero-board episode. Use the most recent archived 128-board sample two to eight plies before onset. Include no-supply episodes. Both arms have exactly the same SHA-ordered roots, sorted UCI moves, private sightings and known own moves. Compare one 500 ms single-CPU attempt per arm, alternating arm order. Stop on first valid current endpoint.",
       endpoint="Verify legal suffix, every intermediate private view, continued game, and known own moves; only suffix-local repetition counts are available. This qualifies no history for live admission or strength. Referee placement is assessed after decisions are sealed."))
    rows=[]
    for game in read(cohort/"protocol.json")["games"]:
        if game["stage"]!="population":continue
        folder=cohort/game["arm"]/game["id"]/"game"
        with (folder/"candidate.jsonl").open() as f: trace=list(map(json.loads,f))
        if not any(r["currentWorlds"]==0 for r in trace):continue
        frames=read(folder/"replay.json")["frames"]
        seat=game["color"];side=seat=="white"
        for empty,group in groupby(trace,key=lambda r:r["currentWorlds"]==0):
            seq=list(group)
            if not empty:continue
            end=seq[0]["ply"]
            record=dict(game=game["id"],side=seat,end=end,terminalEpisode=seq[-1] is trace[-1])
            rows.append(record)
            earlier=[r for r in trace if 2<=end-r["ply"]<=8 and (r.get("residualSample") or {}).get("reason")=="sampled"]
            if not earlier:
                record["supply"]="missing"
                continue
            old=earlier[-1];begin=old["ply"];record.update(supply="available",begin=begin)
            roots=sorted(old["roots"]+old["residualSample"]["extra"],key=lambda f:sha256((old["digest"]+f).encode()).digest())
            views=[f[seat] for f in frames[begin:end+1]]
            own={i:frames[begin+i+1]["move"] for i in range(end-begin) if ((begin+i)%2==0)==side}
            assert len(set(roots))==128 and all(observation(FowBoard(f),side)==views[0] for f in roots)
            for arm in (("deep","wide") if len(rows)%2 else ("wide","deep")):
                record[arm]=witness(roots,views,own,side,arm=="deep",.5)
                receipt=record[arm]
                if receipt["status"]!="witness":continue
                check=FowBoard(receipt["root"]);rep=Counter({position_key(check):1})
                assert receipt["root"] in roots and len(receipt["moves"])==end-begin
                for i,m in enumerate(receipt["moves"]):
                    assert outcome(check,rep) is None and chess.Move.from_uci(m) in fow_moves(check)
                    assert check.turn!=side or m==own[i]
                    check.push_uci(m);rep[position_key(check)]+=1
                    assert observation(check,side)==views[i+1]
                assert check.fen(en_passant="fen")==receipt["fen"] and outcome(check,rep) is None
    save(out/"sealed.json",rows)
    counts=Counter()
    for r in rows:
        counts[r["supply"]]+=1
        if r["supply"]!="available":continue
        frames=read(cohort/"observer"/r["game"]/"game/replay.json")["frames"]
        for arm in ("wide","deep"):
            receipt=r[arm]
            if receipt["status"]=="witness":
                counts[arm+"Witness"]+=1
                board=FowBoard(receipt["fen"]);pieces=board.piece_map()
                match="".join(pieces[k].symbol() if k in pieces else "-" for k in range(64))==frames[r["end"]]["board"]
                counts[arm+"ExactPlacement"]+=match
                counts[arm+"TerminalEpisodeWitness"]+=r["terminalEpisode"]
    save(out/"review.json",dict(episodes=len(rows),counts=dict(counts),sealed=sha(out/"sealed.json")))
    print(dict(counts))


if __name__=="__main__":
    with compute_slot("test two recovery orders on saved private suffixes"):
        run()
