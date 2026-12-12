"""Read the final native tree after the referee seals the outcome of a natural game."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import ast
import gzip
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import prepared_reply_study as base
from benchmarks.greek_gift_model.first_king_loss import grade_move
from referee import Bot, FowBoard, fow_moves, observation, position_key
import referee

DESIGN = Path(__file__).with_name("live_terminal_protocol.json")
PLAN = base.read(DESIGN)
OUT = base.ROOT / "results" / PLAN["id"]
INPUT = base.ROOT / PLAN["inputs"]
ADAPTER = OUT / "postgame-player.py"


def prepare():
    pins = base.read(INPUT/"build.json")
    selection = base.read(base.ROOT/"submission/selected/current.json")
    archive = base.ROOT/selection["archive"]
    assert base.hash_file(archive) == selection["sha256"] == pins["released"] == PLAN["release"]
    assert base.hash_file(INPUT/"probe")==pins["binary"] and base.hash_file(base.ENGINE)==pins["stockfish"]
    assert all(len(side)==4 for side in base.read(INPUT/"parity.json").values())
    with ZipFile(archive) as z:
        code=z.read("player.py").decode()
        assert code == Path(base.player.__file__).read_text()
        for name in z.namelist():
            if name.startswith("benchmarks/") and name.endswith(".py"):
                asset=OUT/"inference"/name
                asset.parent.mkdir(parents=True,exist_ok=True)
                asset.write_bytes(z.read(name))
        data_path=Path("benchmarks/v6_simulated_belief/data.py")
        local_source=ast.parse((base.ROOT/data_path).read_text())
        definitions={ast.dump(t) for t in local_source.body}
        packaged=ast.parse((OUT/"inference"/data_path).read_text())
        assert all(ast.dump(t) in definitions for t in packaged.body if isinstance(t,(ast.Assign,ast.ClassDef,ast.FunctionDef)))
        for name in ("benchmarks/v6_tactical_sampler/server.py","benchmarks/v6_tactical_sampler/cpu_model.py"):
            assert (OUT/"inference"/name).read_bytes()==(base.ROOT/name).read_bytes()
        for name in ("0.npz","1.npz"):
            assert base.hash_file(base.MODEL/name)==pins["models"][name]
    anchor="            if len(line)==64:views.append(line);continue"
    ADAPTER.write_text(replace(code,anchor,'''            if line=="LAB_END":
                receipt = {"lastTurn":seq, "source":row["decisionSource"] if seq else "no decision"}
                if seq and row["decisionSource"]=="search" and row["positions"]<=250000:
                    brain.send(f"LABSUPPORT {seq}\\n".encode())
                    receipt["privateTree"]=brain.read(time.monotonic()+90)
                    if not receipt["privateTree"]:raise RuntimeError("missing live tree")
                elif seq and row["decisionSource"]=="search":
                    receipt["skip"]="pool above 250000"
                else:
                    receipt["skip"]="no completed final search"
                receipt_path=Path(args.metrics).with_suffix(".terminal.json")
                tmp=receipt_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(receipt,allow_nan=False))
                tmp.rename(receipt_path)
                continue
''' + anchor))
    compile(ADAPTER.read_text(),str(ADAPTER),"exec")
    base.save(OUT/"manifest.json",dict(build=base.hash_file(INPUT/"build.json"),protocol=base.hash_file(DESIGN),
              implementation=base.hash_file(Path(__file__)),adapter=base.hash_file(ADAPTER),
              referee=base.hash_file(Path(referee.__file__)),
              capture=base.hash_file(base.ROOT/"vendor/mit-starter/baseline.py"),
              localDataModule=base.hash_file(base.ROOT/data_path),
              packagedPython={str(p.relative_to(OUT/"inference")):base.hash_file(p)
                              for p in (OUT/"inference").rglob("*.py")}))


class PostgameBot(Bot):
    def __init__(self,argv,*args,**kwargs):
        self.terminal_path=None
        super().__init__(argv,*args,**kwargs)
        if str(ADAPTER) in argv:
            self.terminal_path=Path(argv[argv.index("--metrics")+1]).with_suffix(".terminal.json")

    def close(self):
        try:
            if self.terminal_path is not None and self.proc.poll() is None and not self.failure:
                self.send("LAB_END")
                until=time.monotonic()+100
                while not self.terminal_path.is_file() and time.monotonic()<until and self.proc.poll() is None:
                    time.sleep(.02)
        finally:
            super().close()


def native(seed,log):
    return [sys.executable,str(ADAPTER),"--brain",str(INPUT/"probe"),"--role","candidate",
            "--seed",str(seed),"--engine",str(base.ENGINE),"--metrics",str(log)]


def audit(game,folder,side):
    seat=int(side=="black")
    native_log=folder/(side+".jsonl")
    trace=[json.loads(line) for line in native_log.read_text().splitlines()]
    receipt=base.read(native_log.with_suffix(".terminal.json"))
    board=FowBoard()
    repetitions=Counter({position_key(board):1})
    decisions=0
    last=None
    for prev,frame in zip(game["frames"],game["frames"][1:]):
        assert prev[side]==observation(board,not seat)
        move=board.parse_uci(frame["move"])
        assert move in fow_moves(board)
        if board.turn==(not seat):
            n=trace[decisions]
            decisions+=1
            assert n["decision"]==decisions and n["move"]==move.uci() and abs(n["bank"]-prev["clocks"][seat])<1e-4
            elapsed=prev["clocks"][seat]+2-frame["clocks"][seat]
            assert 0<=elapsed<=prev["clocks"][seat] and frame["clocks"][1-seat]==prev["clocks"][1-seat]
            last=dict(turn=decisions,move=move.uci(),bank=n["bank"],legal=sorted(m.uci() for m in fow_moves(board)),
                      referee=grade_move(board,move,prev[side],repetitions),source=n["decisionSource"])
        board.push(move)
        repetitions[position_key(board)]+=1
    assert len(trace)==decisions==receipt["lastTurn"] and last and last["source"]==receipt["source"]
    last["seat"]=side
    if "privateTree" in receipt:
        tree=receipt["privateTree"]
        move=last["move"]
        assert sorted(tree["actions"])==last["legal"] and tree["full"]==trace[-1]["positions"]
        assert tree["path"]==trace[-1]["rootWorlds"] and 0<tree["distinct"]<=tree["path"]
        assert all(0<=a["full"]<=tree["full"] and 0<=a["distinct"]<=tree["distinct"] for a in tree["actions"].values())
        a=tree["actions"][move]
        last.update(pool=tree["full"],unique=tree["distinct"],paths=tree["path"],safe=sum(v["full"]==0 for v in tree["actions"].values()),
                    risk={k:a[k]/tree[k] if tree[k] else None for k in ("full","path","distinct","priorMass","reachMass")},
                    raw=a["rawStrategy"],played=trace[-1]["strategy"][move],
                    compressed=trace[-1].get("overflowUpdates"),receipt=base.hash_file(native_log.with_suffix(".terminal.json")))
        if trace[-1].get("overflowUpdates")==0 and last["referee"]["end"]=="loss":
            assert a["full"]>0
    else:
        last["skip"]=receipt["skip"]
    return last


def play(spec):
    kind,swap=spec
    folder=OUT/(kind+"-"+str(swap))
    folder.mkdir()
    names=["v7","v7"] if kind=="self" else ["v7","capture"]
    seeds=[2473551000,2473551001] if kind=="self" else [2473552000,2473552001]
    if swap:
        names.reverse()
        seeds.reverse()
    sides=("white","black")
    argv=[native(seed,folder/(s+".jsonl")) if name=="v7" else
          [sys.executable,str(base.ROOT/"vendor/mit-starter/baseline.py"),"--seed",str(seed)]
          for name,seed,s in zip(names,seeds,sides)]
    base.save(folder/"inputs.json",dict(names=names,seeds=seeds,commands=argv))
    g=referee.run_match(*argv,base=180,increment=2,match_id=folder.name,white_name=names[0],black_name=names[1])
    with gzip.open(folder/"replay.json.gz","xt") as f:
        json.dump(g,f)
    assert g["result"]!="*" and not g.get("failedSide"), (folder.name,g.get("reason"))
    records=[audit(g,folder,s) for name,s in zip(names,sides) if name=="v7"]
    result=dict(id=folder.name,result=g["result"],reason=g["reason"],seats=records)
    base.save(folder/"audit.json",result)
    return result


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    prepare()
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(OUT/"inference/benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    with patch.object(referee,"Bot",PostgameBot),ThreadPoolExecutor(max_workers=2) as lanes:
        games=list(lanes.map(play,[(style,swap) for swap in (0,1) for style in ("self","capture")]))
    seats=[s for g in games for s in g["seats"]]
    losses=[s for s in seats if s["referee"]["end"]=="loss" and "receipt" in s]
    assert len(games)==4 and len(seats)==6
    base.save(OUT/"result.json",dict(qualified=len(losses)>=2,games=games,trackedSeats=len(seats),
              liveReports=sum("receipt" in s for s in seats),liveLosses=len(losses)))


if __name__=="__main__":
    with base.compute_slot(PLAN["id"]):
        main()
