"""Find common attacking moves in the opponent's reconstructed private belief."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

from benchmarks.v7_opening_clocks import prepared_reply_study as base
sys.path.insert(0,str(base.ROOT/"agent"))
from reference.native import NativeBelief
from referee import FowBoard, fow_moves, observation, outcome, position_key

DESIGN=Path(__file__).with_name("live_escape_reply_protocol.json")
PLAN=base.read(DESIGN)
SOURCE=base.ROOT/"results"/PLAN["source"]
OUT=base.ROOT/"results"/PLAN["id"]


def wins_on_next_reply(board, attack, history):
    actor=board.turn
    winner="1-0" if actor else "0-1"
    board.push(attack)
    key=position_key(board)
    history[key]+=1
    try:
        end=outcome(board,history)
        if board.king(not actor) is None or end and end[0]==winner:
            return True
        if end:
            return False
        for answer in fow_moves(board):
            board.push(answer)
            last=position_key(board)
            history[last]+=1
            try:
                end=outcome(board,history)
                if not end or end[0]!=winner:
                    return False
            finally:
                history[last]-=1
                board.pop()
        return True
    finally:
        history[key]-=1
        board.pop()


def review(folder, losing, lib):
    with gzip.open(folder/"replay.json.gz","rt") as f:
        game=json.load(f)
    attacker="black" if losing=="white" else "white"
    actor=attacker=="white"
    last=base.read(folder/(losing+".terminal.json"))["privateTree"]
    alternatives=sorted(m for m,a in last["actions"].items() if a["full"]==0)
    actor_log=[json.loads(s) for s in (folder/(attacker+".jsonl")).read_text().splitlines()]
    b=FowBoard()
    repetitions=Counter({position_key(b):1})
    pool=NativeBelief(actor,capacity=4_000_000,library=lib)
    try:
        for i,f in enumerate(game["frames"][:-1]):
            assert observation(b,actor)==f[attacker]
            pool.observe(f[attacker])
            if b.turn==actor:
                assert len(pool.positions)==actor_log[i//2]["positions"]
                played=b.parse_uci(game["frames"][i+1]["move"])
                pool.record_move(played)
            if i<len(game["frames"])-2:
                b.push_uci(game["frames"][i+1]["move"])
                repetitions[position_key(b)]+=1
        assert b.turn!=actor
        results=[]
        for escape in alternatives:
            branch=pool.clone()
            try:
                future=b.copy(stack=False)
                future.push_uci(escape)
                real_history=repetitions.copy()
                real_history[position_key(future)]+=1
                terminal=outcome(future,real_history)
                if terminal:
                    results.append(dict(move=escape,terminal=terminal))
                    continue
                branch.observe(observation(future,actor))
                n=len(branch.positions)
                assert 0<n<=250000
                private_board=branch.board_at(0)
                menu={m.uci() for m in fow_moves(private_board)}
                common=set(menu)
                truth_matches=0
                for hidden in branch.positions.values():
                    assert observation(hidden,actor)==observation(future,actor)
                    assert menu=={m.uci() for m in fow_moves(hidden)}
                    truth_matches+=int(position_key(hidden)==position_key(future))
                    common={m for m in common if wins_on_next_reply(hidden,hidden.parse_uci(m),Counter())}
                assert truth_matches
                true_forcing=sorted(m.uci() for m in fow_moves(future) if wins_on_next_reply(future,m,real_history))
                results.append(dict(move=escape,attackingPool=n,privateForcing=sorted(common),
                               refereeForcing=true_forcing,verifiedCommon=sorted(common.intersection(true_forcing)),
                               samePosition=truth_matches))
            finally:
                branch.close()
        return dict(loser=losing,game=folder.name,original=game["frames"][-1]["move"],escapes=results)
    finally:
        pool.close()


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    native=base.ROOT/"results/local-v7-terminal-root-reconstruction-2026-11-22-v1"
    source=native/"sources/belief.cpp"
    assert base.hash_file(source)==base.read(native/"build.json")["sources"]["belief.cpp"]
    lib=OUT/"exact.so"
    subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",source,"-o",lib],check=True)
    live=base.read(SOURCE/"result.json")
    assert live["qualified"]
    rows=[review(SOURCE/g["id"],r["seat"],lib) for g in live["games"] for r in g["seats"]
          if r["referee"]["end"]=="loss" and "receipt" in r]
    base.save(OUT/"result.json",dict(games=rows,source=base.hash_file(source),
              liveInputs=base.hash_file(SOURCE/"result.json"),code=base.hash_file(Path(__file__)),
              protocol=base.hash_file(DESIGN),binary=base.hash_file(lib)))


if __name__=="__main__":
    with base.compute_slot(PLAN["id"]):
        main()
