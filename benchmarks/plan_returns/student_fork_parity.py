"""Compare the actual private fork RPC with an independent replay of the original learner."""
from pathlib import Path
from collections import Counter
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.worker_v3 import restore_referee
from benchmarks.plan_returns.terminal_player import Seat
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.terminal_plan_player import load


def check_case(plan,source,original,case,index,encoder,weights):
    private=read(ROOT/Path(plan["cases"]).parent/case["teacherInput"])
    assert sha(ROOT/Path(plan["cases"]).parent/case["teacherInput"])==case["privateInputSha256"]
    game=read(source/case["game"]/"game/replay.json")
    white=private["side"]=="white"
    cases=[]
    for treatment in (0,1):
        rng_seed=plan["seed"]+index
        enemy=np.random.default_rng(rng_seed+2000)
        actor=Seat(white,encoder,np.random.default_rng(case["originSeed"]),"plan",weights=weights)
        for ply,frame in enumerate(game["frames"][:case["ply"]+1]):
            assert frame[private["side"]]==private["observations"][ply]
            actor.history.observe(frame[private["side"]])
            if (ply%2==0)==white and ply<case["ply"]:
                chosen,_=actor.choose()
                assert chosen.uci()==game["frames"][ply+1]["move"]
                actor.history.tracker.record_move(chosen)
        chosen,moves=actor.choose()
        assert chosen.uci()==case["studentMove"]
        forced=moves[(moves.index(chosen)+treatment)%len(moves)]
        actor.history.tracker.record_move(forced)
        actor.policy.rng=np.random.default_rng(rng_seed)
        board,reps,clocks=restore_referee(game,case["ply"])
        requests=[dict(side=private["side"]),dict(op="restore",seconds=120.,observations=private["observations"],ownMoves=private["ownMoves"]),dict(op="force",move=forced.uci())]
        root_decision=(chosen.uci(),actor.policy.option,actor.policy.turn)
        post=[]
        board.push(forced);reps[position_key(board)]+=1
        for step in range(12):
            if outcome(board,reps):
                break
            view=observation(board,white)
            requests.append(dict(op="observe",observation=view))
            actor.history.observe(view)
            legal=sorted(fow_moves(board),key=lambda m:m.uci())
            if board.turn==white:
                move,menu=actor.choose()
                assert legal==menu
                post.append((len(requests),move.uci(),view,[m.uci() for m in legal],actor.policy.option,actor.policy.turn))
                requests.append(dict(op="play",clock=clocks[int(not white)],increment=2.,iterations=None))
                actor.history.tracker.record_move(move)
            else:
                move=legal[int(enemy.integers(len(legal)))]
            board.push(move);reps[position_key(board)]+=1
        requests.append(dict(op="close"))
        cmd=[sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/student_fork_actor.py"),
             "--encoder",str(ROOT/original["encoder"]),"--weights",str(ROOT/original["models"]["reward"]),
             "--original-seed",str(case["originSeed"]),"--continuation-seed",str(rng_seed)]
        result=subprocess.run(cmd,input="".join(json.dumps(r)+"\n" for r in requests),text=True,capture_output=True,
                              timeout=30,check=True)
        rows=list(map(json.loads,result.stdout.splitlines()))
        assert len(rows)==len(requests) and rows[0]["ready"] and rows[-1]["closed"]
        assert rows[1]["observation"]==private["observations"][-1] and rows[1]["legal"]==[m.uci() for m in moves]
        assert rows[2]["forced"]==forced.uci() and (rows[2]["original"],rows[2]["option"],rows[2]["turn"])==root_decision
        for i,m,view,legal,option,turn in post:
            assert (rows[i]["row"]["option"],rows[i]["row"]["turn"])==(option,turn)
            assert rows[i]["move"]==m and rows[i]["observation"]==view and rows[i]["legal"]==legal
        cases.append(dict(side=private["side"],original=chosen.uci(),assigned=forced.uci(),after=len(post),terminal=outcome(board,reps)))
    return cases


def study():
    protocol=ROOT/"benchmarks/plans/student-fork-parity-2026-11-16-v1.json"
    plan=read(protocol)
    dest=ROOT/plan["output"];dest.mkdir(exist_ok=False)
    source=ROOT/plan["source"];original=read(source/"protocol.json")
    encoder=Player(ROOT/original["encoder"]);weights=load(ROOT/original["models"]["reward"])
    rows={}
    for i,record in enumerate(read(ROOT/plan["cases"])):
        if record["reached"]:
            rows[record["game"]]=check_case(plan,source,original,record,i,encoder,weights)
    counts=Counter()
    for treatments in rows.values():
        for t in treatments:
            counts.update(calls=1,subsequentStudentDecisions=t["after"],changed=int(t["assigned"]!=t["original"]),earlyTerminal=int(bool(t["terminal"])))
    assert len(rows)==36 and counts["calls"]==72 and counts["changed"]==36
    save(dest/"cases.json",rows)
    pins=[protocol,Path(__file__).resolve(),ROOT/plan["cases"],ROOT/"benchmarks/plan_returns/student_fork_actor.py",
          ROOT/original["encoder"],ROOT/original["models"]["reward"]]
    review=dict(positions=len(rows),contracts=counts,pins={str(f.relative_to(ROOT)):sha(f) for f in pins})
    save(dest/"review.json",review); print(review["contracts"])


if __name__=="__main__":
    with compute_slot("verify private student continuation state and wire parity"):
        study()
