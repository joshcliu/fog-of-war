"""Replay the simulated opponent's own transcript through the unmodified V6 decision worker."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for
from benchmarks.v6_opponent_history.memory_comparison import keys
from benchmarks.v6_opponent_history.siblings import path_record, referee

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def replay(opponent, path, plan):
    board, _, histories=path_record(path)
    assert board.turn==opponent
    private=histories[opponent]
    assert private[-1]==referee.observation(board,opponent)
    args=args_for(ROOT/plan["binary"],ROOT/plan["engine"])
    args.seed=plan["seed"]
    args.rounds=plan["rounds"]
    worker=Worker(args,"candidate","w" if opponent else "b")
    try:
        packets=[]
        views=[]
        # Action records appear immediately after that seat's decision view.
        # Use them as the actual move in the next packet, including off-policy actions.
        actual="-"
        for event in private:
            if event.startswith("move "):
                packets.append((actual,views))
                actual,views=event.split()[1],[]
            else:
                views.append(event)
        packets.append((actual,views))
        assert len(packets[0][1])==1+int(not opponent)
        assert all(len(views)==2 for _,views in packets[1:])
        for turn,(actual,views) in enumerate(packets,1):
            end=time.monotonic()+60
            worker.send(wire(turn,actual,"-",180,end,views))
            row=worker.read(end)
            if not row or row["seq"]!=turn:
                raise RuntimeError("missing decision receipt")
        legal=sorted(m.uci() for m in referee.fow_moves(board))
        if row["choice"]!="-":
            assert row["choice"] in legal
        evidence={key:row.get(key) for key in ("choice","strategy","positions","iterations","expansions","empty")}
        return keys(private), legal, evidence
    finally:
        worker.close()

def main(path):
    plan=read(path)
    with compute_slot(plan["id"]):
        for name,pin in plan["hashes"].items():
            assert digest(ROOT/name)==pin,name
        pairs=[(c["game"],kind,c["side"]=="black",v["path"],v["other"])
               for c in read(ROOT/plan["examples"])["cases"] for kind,v in c["examples"].items()]
        witness=read(ROOT/plan["memory"])["transpositionWitness"]["whiteMovesInOppositeOrder"]
        pairs.append(("pawn-move-order","transposition",False,*witness))
        output=ROOT/"results"/plan["id"]
        output.mkdir(exist_ok=False)
        (output/"protocol.json").write_bytes(path.read_bytes())
        counts=Counter()
        for i,(game,kind,side,left,right) in enumerate(pairs):
            mem_a, legal_a, a = replay(side,left,plan)
            mem_b, legal_b, b = replay(side,right,plan)
            eq={k:mem_a[k]==mem_b[k] for k in mem_a}
            assert legal_a==legal_b and eq["currentAndOwnMoves"]
            if eq["full"]:
                assert a==b, (game,kind,a,b)
            searched=all(r["choice"] not in (None,"-") for r in (a,b))
            changed=searched and a["choice"]!=b["choice"]
            row=dict(game=game,kind=kind,opponent="white" if side else "black",same=eq,paths=[left,right],
                     legal=legal_a,searched=searched,actionChanged=changed,decisions=[a,b])
            (output/f"{i:02}.json").write_text(json.dumps(row,indent=2)+"\n")
            counts[(kind,"pairs")]+=1
            counts[(kind,"bothSearched")]+=int(searched)
            counts[(kind,"differentAction")]+=int(changed)
            counts[(kind,"sameLastSightDifferentAction")]+=int(changed and eq["lastSightAndOwnMoves"])
        summary={k:{measure:n for (kind,measure),n in counts.items() if kind==k}
                 for k in {kind for kind,_ in counts}}
        (output/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
        print(json.dumps(summary))

if __name__=="__main__":
    main(Path(sys.argv[1]))

