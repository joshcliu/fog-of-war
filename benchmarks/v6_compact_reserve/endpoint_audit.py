"""Log exact recovered positions from a separate private replay before opening referee labels."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.overflow_fork.family import referee
from benchmarks.v6_live_forks.controller import replace

ROOT=Path(__file__).resolve().parents[2]


def possibilities(fens, own_actions, side):
    """Advance with the actor's own moves and its two subsequent observations only."""
    current=set(fens)
    trace=[]
    for move,post,pre in own_actions:
        advanced=set()
        for fen in current:
            board=referee.FowBoard(fen)
            m=referee.chess.Move.from_uci(move)
            if m not in referee.fow_moves(board):
                continue
            board.push(m)
            if referee.observation(board,side)!=post or referee.outcome(board,Counter()):
                continue
            for reply in referee.fow_moves(board):
                child=board.copy(stack=False)
                child.push(reply)
                if referee.observation(child,side)==pre and referee.outcome(child,Counter()) is None:
                    advanced.add(child.fen(en_passant="fen",promoted=True))
        current=advanced
        trace.append(len(current))
    return trace


def save(path,data):
    path.write_text(json.dumps(data,indent=2)+"\n")


def run(path):
    plan=json.loads(path.read_text())
    for name,pin in plan["pins"].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:
            raise ValueError(name)
    src=ROOT/plan["source"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    # The only native change prints the already-selected endpoints after all timed work.
    instrument=replace((src/"cold_contract.cpp").read_text(),"            return 0;",'''            if(found) for (const auto& board:live.pool.states) std::cout<<to_fen(board)<<std::endl;
            return 0;''')
    cpp=out/"endpoint.cpp"
    cpp.write_text(instrument)
    binary=out/"endpoint"
    subprocess.run(["c++","-O3","-pthread","-std=c++17","-I",src,cpp,"-o",binary],check=True)
    panel=ROOT/plan["linux"]
    cases=[]
    for case in plan["cases"]:
        spec=json.loads((panel/case/"spec.json").read_text())
        args=[binary,"packed",spec["side"],str(spec["nativeSeed"]),"4000000","262144","491520",str(spec["bank"])]
        proc=subprocess.run(args,input=(ROOT/spec["wire"]).read_text(),text=True,capture_output=True,timeout=360)
        (out/(case+".stderr")).write_text(proc.stderr)
        proc.check_returncode()
        lines=proc.stdout.splitlines()
        row=json.loads(lines[0])
        candidates=lines[1:]
        assert len(candidates)==row["verifiedEndpoints"] and row["firstEmptyDecision"]==spec["decision"]
        save(out/(case+"-private.json"),dict(replay=row,endpointFens=candidates))
        cases.append((spec,candidates))
    # Referee truth is read only after all private results have been frozen.
    rows=[]
    for spec,fens in cases:
        ply=2*(spec["decision"]-1)+int(spec["side"]=="black")
        side=spec["side"]=="white"
        with gzip.open(ROOT/Path(spec["receipt"]).parent/"replay.json.gz","rt") as stream:
            frames=json.load(stream)["frames"]
        board=referee.FowBoard()
        for frame in frames[1:ply+1]:
            board.push(board.parse_uci(frame["move"]))
        assert referee.observation(board,side)==frames[ply][spec["side"]]
        exact=board.fen(en_passant="fen",promoted=True)
        mine=[(frames[i+1]["move"],frames[i+1][spec["side"]],frames[i+2][spec["side"]])
              for i in range(ply,min(ply+6,len(frames)-3),2)]
        stream=possibilities(fens,mine,side)
        positive=possibilities([exact],mine,side)
        assert all(n>0 for n in positive)
        boards=[referee.FowBoard(s) for s in fens]
        assert all(referee.observation(s,side)==frames[ply][spec["side"]] and s.turn==side for s in boards)
        differences=[sum(board.piece_at(i)!=s.piece_at(i) for i in range(64)) for s in boards]
        rows.append(dict(case=spec["id"],historicalFEN=exact,privateEndpointCount=len(fens),
            exactFEN=exact in fens,correctPlacement=0 in differences,differingSquareCounts=differences,
            supportedAtNextTurns=stream,truthPositiveControl=positive))
    save(out/"summary.json",dict(cases=rows,scope="Separate Mac reconstruction; offline scoring after endpoint selection. Future compatibility checks lack repetition history before the origin."))
    print(rows,flush=True)


if __name__=="__main__":
    with compute_slot("Offline assessment of the four newly recovered positions"):
        run(Path(sys.argv[1]))
