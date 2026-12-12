"""Replay one private seat and ask for its observations after its answer."""
import argparse
import hashlib
import json
import os
import runpy
import sys
import time
from pathlib import Path
from types import SimpleNamespace


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("replica", type=int)
    p.add_argument("until_ply", type=int)
    a = p.parse_args()
    base = Path(__file__).resolve().parent
    pkg = base / "package"
    case = json.loads(a.case.read_text())
    os.chdir(pkg)
    for k in list(os.environ):
        if k.startswith("FOW_"):
            del os.environ[k]
    os.environ.update(runpy.run_path(str(pkg/"launch.py"))["DEFAULTS"])
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(pkg/"benchmarks/v6_tactical_sampler/server.py"), FOW_PRIOR_MODEL=str(pkg/"model"),
                      OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    sys.path.insert(0,str(pkg))
    import player
    runpy.run_path(str(pkg/"thp_policy.py"))["configure"](allow_unsupported=True)
    key = "v15-package-layout-v2/" + case["id"] + (f"/{a.replica}" if a.replica else "")
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") >> 1
    # RC18 resolves its move model and opening book relative to /proc/self/exe.
    args = SimpleNamespace(brain=str(pkg/"bin/audit-brain"), engine=str(pkg/"bin/stockfish14"), seed=seed, rounds=0)
    side = case["color"][0]
    actual = "-"
    lines = player.OpeningLines(side,seed)
    candidate = player.Worker(args, "candidate", side)
    standby = None
    output = base/"rows"/f"{case['id']}-{a.replica}.jsonl"
    try:
        args.brain = str(pkg/"bin/brain")
        standby = player.Worker(args, "standby", side)
        with output.open("x", buffering=1) as dest:
            for seq,t in enumerate(case["turns"],1):
                ply = 2*seq - int(side == "w")
                if a.until_ply and ply > a.until_ply:
                    break
                start = time.monotonic()
                bank = t["bank"]
                deadline = start + bank - min(2., bank*.25)
                proposal = lines.propose(t["views"])
                pkt = player.wire(seq,actual,"?"+proposal if proposal else "-",bank,deadline,t["views"])
                standby.send(pkt)
                stand = standby.read(start+bank)
                if not stand or stand["seq"] != seq:
                    raise RuntimeError("standby failure")
                candidate.send(pkt)
                ans = candidate.read(deadline)
                if not ans or ans["seq"] != seq:
                    raise RuntimeError("deadline or sequence failure")
                choice, source = ans["choice"], "search"
                if choice == "-":
                    choice, source = stand["choice"], "standby"
                if proposal:
                    risk, least = ans.get("lineRisk"), ans.get("lineRiskLeast")
                    safe = seq == 1 if risk is None or least is None else risk-least < float(os.environ["FOW_LINE_VETO"])
                    if safe:
                        choice, source = proposal, "opening"
                    else:
                        lines.active = False
                actual = t["move"]
                lines.played(actual)
                if t["query"]:
                    candidate.send(("AUDIT "+actual+"\n").encode())
                    audit = candidate.read(time.monotonic()+90)
                    if audit is None or audit["pool"]["n"] != ans["positions"]:
                        raise RuntimeError("pool audit mismatch")
                    if ans.get("rootWorlds",0) != audit["roots"]["n"]:
                        raise RuntimeError("root roster mismatch")
                    print(json.dumps(dict(id=case["id"],replica=a.replica,seed=seed,ply=ply,
                                          arenaMove=actual,choice=choice,source=source,brainChoice=ans["choice"],
                                          probability=ans.get("strategy",{}).get(actual,0),**audit)),file=dest)
        output.with_suffix(".done").touch()
    finally:
        candidate.close()
        if standby:
            standby.close()


if __name__ == "__main__":
    main()
