"""Seal two-clock-second tactical and ordinary private search choices before terminal continuations."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
PAYLOAD=ROOT/"results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated"
sys.path[:0]=[str(PAYLOAD/"correctness/native"),str(PAYLOAD/"correctness/source/src"),str(PAYLOAD/"runtime/site-packages"),
              str(PAYLOAD),str(PAYLOAD/"vendor/mit-starter"),str(ROOT)]
from benchmarks.compute_slot import compute_slot
from benchmarks.durable_defense.policy import choose


def run_case(args):
    case, base, pinned, cpus = args
    os.sched_setaffinity(0, cpus)
    import chess
    import fow_bounded
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    configure(PAYLOAD/"runtime/stockfish", enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1",FOW_EQ_CF_REACH="1")
    def load(path):
        data=(ROOT/path).read_bytes()
        assert sha256(data).hexdigest()==pinned[path], path
        return data
    private=json.loads(load(f"{base}/{case['id']}/{case['side']}-private.json"))
    rows={r["ply"]:r for r in map(json.loads,load(case["folder"]+"/candidate.jsonl").splitlines())}
    origin=rows[case["ply"]]
    c=Controller(case["side"]=="white",case["originSeed"],catastrophe_shortcircuit=True)
    try:
        start=monotonic()
        for ply, view in enumerate(private["observations"]):
            if str(ply-1) in private["ownMoves"]:
                c.own=chess.Move.from_uci(private["ownMoves"][str(ply-1)])
            c.accept([view])
            if ply in rows:
                for item in rows[ply]["slices"]:
                    count=item["steps"]
                    if count:
                        done=c.enum.native.advance(5.,count)
                        assert done==count or c.enum.native.finished()
        assert c.history.current==private["observations"][-1] and c.history.ply==case["ply"]
        menu={m.uci() for m in c.history.legal_moves()}
        assert set(case["actions"])<=menu and menu==set(origin["kingGuard"]["counts"])
        note=dict(parent=case["index"],restoreSeconds=monotonic()-start)
        note["tactical"]=choose(origin,c.history.current,menu,case["side"]=="white",case["originSeed"])
        assert note["tactical"]["seconds"] < 2.10
        ordinary=dict(action=0,status="unavailable",seconds=0.)
        note["ordinary"]=ordinary
        if (c.enum.digest,c.enum.size)!=(origin["digest"],origin["currentWorlds"]):
            ordinary["status"]="unmatched reconstructed support"
            return note
        c.strategy._engine.rng.seed(121206100+case["index"])
        start=monotonic()
        with patch.object(fow_bounded,"budget",lambda *a:2.):
            _,row=c.play([],private["clock"],2.)
        elapsed=monotonic()-start
        guard=row.get("kingGuard") or {}
        vals=[(guard.get("values") or {}).get(a) for a in case["actions"]]
        assert row["move"] in menu
        ordinary.update(seconds=elapsed,values=vals,iterations=row["iterations"],source=row["source"])
        if (elapsed<=2.1 and row["source"] in ("search","search_checkpoint") and not row["error"]
                and guard.get("completed") and all(v is not None for v in vals)):
            ordinary.update(action=int(vals[1]>vals[0]),status="measured")
        else:
            ordinary["status"]="no in-budget completed pair"
        return note
    finally:
        c.close()


def main(path, output):
    plan=json.loads(path.read_text())
    with compute_slot("durable defense private selector comparison"):
        for name, expected in {**plan["hashes"],**plan["remoteHashes"]}.items():
            assert sha256((ROOT/name).read_bytes()).hexdigest()==expected,name
        output.mkdir(exist_ok=False)
        pinned={**plan["hashes"],**plan["remoteHashes"]}
        cpus=sorted(os.sched_getaffinity(0))
        n=min(4,len(cpus))
        args=[(c,plan["discovery"],pinned,[cpus[c["index"]%n]]) for c in plan["cases"].values()]
        with ProcessPoolExecutor(n) as pool:
            for case in pool.map(run_case,args):
                with (output/f"choice-{case['parent']:03d}.json").open("x") as fh:
                    json.dump(case,fh,allow_nan=False)
        print("sealed",len(args),"choices",flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
