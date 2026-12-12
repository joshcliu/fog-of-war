"""Exercise late activation of real native actors using the MIT private observations."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for
from benchmarks.v6_checkpoint_handoff import build

PREFIX = "d2d4 d7d5 c1f4 g8f6 e2e3 e7e6 f1d3 b8d7 g1f3 c7c5".split()
LIMIT = 64*1024*1024
SOURCE = "results/local-v6-helper-queue-2026-11-21-v1/sources"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    with path.open("x") as f:
        print(json.dumps(data, indent=2),file=f)


def ask(worker, command):
    worker.send(command)
    row=worker.read(time.monotonic()+45)
    if row is None:
        raise RuntimeError("worker failed to reply before test deadline")
    return row


def confirm_file(data, board, side, events):
    header=struct.Struct("=7Q")
    record=struct.Struct("=10Q4i")
    _,seq,owner,started,pending,count,nbytes = header.unpack_from(data)
    assert (seq,owner,started,pending)==(5,int(side),1,0)
    end=header.size+record.size*count
    assert len(data)==end+nbytes and data[end:].decode().splitlines()==events
    actual=(*[int(getattr(board, k)) for k in ("pawns","knights","bishops","rooks","queens","kings")],
            *board.occupied_co,board.promoted,board.castling_rights,board.halfmove_clock,board.fullmove_number,
            board.ep_square if board.ep_square is not None else -1, int(board.turn))
    assert actual in record.iter_unpack(memoryview(data)[header.size:end])
    return count


def exercise(brain, engine, side, directory):
    color="w" if side else "b"
    file=directory/("white.anchor" if side else "black.anchor")
    args=args_for(brain,engine)
    def start(role, path=file, who=color):
        key="FOW_EXPORT_ANCHOR" if role=="candidate" else "FOW_HELPER_ANCHOR"
        with patch.dict(os.environ,{key:str(path),"FOW_BOOKMARK":"1"}):
            return Worker(args,role,who)
    def reject(path, turn, budget, who=color):
        w=start("queued-helper",path,who)
        try:
            try:
                ask(w,f"MAP {turn} {budget} 4\n".encode())
            except RuntimeError:
                assert w.proc.wait(timeout=10)!=0
                return
            raise RuntimeError("invalid checkpoint accepted")
        finally:
            w.close()

    board=referee.FowBoard()
    transcript=[]
    previous="-"
    views=[]
    outputs=[]
    next_move=None
    actors={}
    with ExitStack() as stack:
        primary=start("candidate")
        stack.callback(primary.close)
        for ply in range(16):
            views.append(referee.observation(board,side))
            if board.turn==side:
                seq=1+ply//2
                if previous!="-":
                    transcript.append("a:"+previous)
                transcript.extend("o:"+v for v in views)
                packet=wire(seq,previous,"-",25,time.monotonic()+35,views)
                views=[]
                row=ask(primary,packet)
                assert row["consumed"]==transcript
                if seq==5:
                    assert ask(primary,b"EXPORT 5 100\n")["status"]=="budget" and not file.exists()
                    tick=time.monotonic()
                    receipt=ask(primary,f"EXPORT 5 {LIMIT}\n".encode())
                    elapsed=time.monotonic()-tick
                    assert receipt["status"]=="published"
                    raw=file.read_bytes()
                    boards=confirm_file(raw,board,side,transcript)
                    assert boards==receipt["boards"]==row["positions"]
                    pin=sha(file)
                    assert ask(primary,f"EXPORT 5 {LIMIT}\n".encode())["status"]=="exists" and sha(file)==pin
                    damaged=file.with_suffix(".truncated")
                    damaged.write_bytes(raw[:-1]);damaged.chmod(0o400)
                    reject(damaged,5,LIMIT)
                    damaged.unlink()
                    reject(file,4,LIMIT)
                    reject(file,5,100)
                    reject(file,5,LIMIT,"b" if side else "w")
                    starts={}
                    for mode in ("COPY","MAP"):
                        helper=start("queued-helper")
                        stack.callback(helper.close)
                        actors[mode]=helper
                        starts[mode]=ask(helper,f"{mode} 5 {LIMIT} 4\n".encode())
                    assert starts["COPY"]==starts["MAP"] and starts["MAP"]["boards"]==boards
                    assert starts["MAP"]["consumed"]==transcript
                    file.unlink()
                    export=dict(boards=boards,bytes=len(raw),sha256=pin,copySeconds=elapsed,
                                sampleDigest=starts["MAP"]["sampleDigest"])
                if seq>5:
                    responses={mode:ask(actor,packet) for mode,actor in actors.items()}
                    official={m.uci() for m in referee.fow_moves(board)}
                    for mode,reply in responses.items():
                        assert reply["consumed"]==transcript and reply["seq"]==seq and reply["pending"]==0
                        assert reply["choice"] in official and reply["searchedRoots"]>0
                    keys=["choice","sampleDigest","searchedRoots","survivors","bookmarkBoards"]
                    if seq==6:
                        keys+=["probeDigest","probeCount"]
                        assert (responses["MAP"]["probeCount"]>0) == (boards>1024)
                    assert all(responses["MAP"][k]==responses["COPY"][k] for k in keys)
                    next_move=responses["MAP"]["choice"]
                    outputs.append(dict(seq=seq,primary=row["choice"],**{k:responses["MAP"][k] for k in keys}))
                    if seq==7:
                        board.push_uci(next_move)
                        break
                else:
                    next_move=PREFIX[ply]
                previous=next_move
            elif ply<len(PREFIX):
                next_move=PREFIX[ply]
            else:
                choices=[]
                for move in referee.fow_moves(board):
                    child=board.copy();child.push(move)
                    if not referee.outcome(child,{referee.position_key(child):1}):
                        choices.append(move.uci())
                next_move=sorted(choices)[0]
            assert next_move in {m.uci() for m in referee.fow_moves(board)}
            board.push_uci(next_move)
    assert len(outputs)==2
    return dict(color=color,export=export,decisions=outputs)


def run(path=None):
    if path:
        plan=json.loads(path.read_bytes())
    else:
        plan=dict(id="local-v6-checkpoint-handoff-2026-11-21-v2",base=SOURCE,engine="reference/assets/stockfish14")
    out=ROOT/"results"/plan["id"]
    with compute_slot(plan["id"]):
        for name,pin in (plan.get("hashes",{}) | plan.get("remoteHashes",{})).items():
            assert sha(ROOT/name)==pin,name
        out.mkdir(exist_ok=False)
        if path:
            shutil.copyfile(path,out/"protocol.json")
        brain=build.build(ROOT/plan["base"],out)
        with tempfile.TemporaryDirectory(prefix="fow-cp-") as tmp:
            cases=[exercise(brain,ROOT/plan["engine"],side,Path(tmp)) for side in (True,False)]
        pins=[*sorted(Path(__file__).parent.glob("*")),*sorted((ROOT/plan["base"]).iterdir()),brain,ROOT/plan["engine"]]
        save(out/"summary.json",dict(cases=cases,fullGames=0,pins={str(p.relative_to(ROOT)):sha(p) for p in pins if p.is_file()}))
        print([(c["color"],c["export"]["boards"],[r["choice"] for r in c["decisions"]]) for c in cases])

if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else None)
