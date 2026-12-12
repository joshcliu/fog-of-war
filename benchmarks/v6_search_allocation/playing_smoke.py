"""Put the playing selector on both sides of the ordinary 180+2 supervisor."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import shlex
import shutil
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_search_allocation.boundary_probe import digest


def run(p,path):
    artifacts=ROOT/p["artifacts"]
    for file,pin in p["pins"].items():
        if digest(ROOT/file)!=pin:raise ValueError(f"Changed fixture {file}")
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    wrappers={}
    for mode in ("shadow","challenger"):
        wrapper=out/(mode+".sh")
        wrapper.write_text("#!/bin/sh\nunset FOW_RESEARCH_ALLOCATION_AUDIT\nexport FOW_RESEARCH_ALLOCATION_MODEL="+
                           shlex.quote(str(artifacts/(mode+".txt")))+"\nexec "+shlex.quote(str(artifacts/"brain"))+' "$@"\n')
        wrapper.chmod(0o700);wrappers[mode]=wrapper

    def play(s):
        dest=out/s["id"];dest.mkdir()
        g=live.Game()
        with ExitStack() as scope:
            modes=s["roles"];seats=[]
            for i,mode in enumerate(modes):
                args=SimpleNamespace(brain=wrappers[mode],role="candidate",seed=s["seed"]+1000000*i,
                                     engine=ROOT/p["engine"],rounds=0,laboratory=False,metrics=None)
                seat=live.Seat(live.CONTROL,args,("w","b")[i]);scope.callback(seat.close);seats.append(seat)
            end=live.play(g,seats,p["maxPlies"])
        outcome=end or dict(result="*",reason="engineering horizon",failedSide=None)
        live.log_game(dest,"game",g,outcome)
        audit_board=live.referee.FowBoard()
        for i,(before,after) in enumerate(zip(g.frames,g.frames[1:])):
            audit_board.push(audit_board.parse_uci(after["move"]))
            assert after==live.referee.make_frame(audit_board,after["clocks"],after["move"])
            assert before["clocks"][1-i%2]==after["clocks"][1-i%2] and 0<after["clocks"][i%2]<=before["clocks"][i%2]+2.001
        stats={}
        for i,mode in enumerate(modes):
            rows=g.trace[i::2]
            selected=[r for r in rows if r.get("allocationMode") in ("native","challenger")]
            assert all("auditRows" not in r for r in rows)
            assert mode!="shadow" or all(r["allocationMode"]=="native" and r["targetCompleted"]==0 for r in selected)
            stats[mode]=dict(plies=len(rows),scored=len(selected),active=sum(r.get("targetCompleted",0)>0 for r in rows),
                expansions=sum(r.get("targetCompleted",0) for r in rows),nonsearch=sum(r.get("decisionSource")!="search" for r in rows))
        result=dict(id=s["id"],outcome=outcome,plies=len(g.trace),stats=stats,finalClocks=g.clocks,
                    passed=not outcome["failedSide"] and stats["challenger"]["active"]>=3 and stats["shadow"]["scored"]>=3)
        (dest/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(play,p["games"]))
    summary=dict(passed=all(r["passed"] for r in rows),games=rows,scope="bounded CPU deployment exercise")
    (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    with compute_slot("v6 game-clock allocator deployment exercise"):
        run(json.loads(path.read_text()),path)
