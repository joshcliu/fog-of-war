"""Stress the packaged two-search controller with bounded cold starts and disjoint lanes."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compiled_reach.width_study import case_from
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.second_opinion.build import build
from benchmarks.submission_composition.study import read,save,sha,unpack
from referee import Bot,FowBoard,observation,fow_moves


def wire(payload, plan, out):
    checks=[]
    for color in (True,False):
        board=FowBoard()
        side="white" if color else "black"
        log=out/(side+".jsonl")
        bot=Bot([str((ROOT/plan["python"]).absolute()),"-I","-S","-B",str(payload/"launch.py"),
                 "--seed",str(plan["wireSeed"]+int(not color)),"--metrics",str(log)],color,180.,2.)
        try:
            ply=0
            bot.observe(observation(board,color),ply)
            for _ in range(8):
                if board.turn==color:
                    actual, elapsed=bot.move(180.)
                    assert actual in {m.uci() for m in fow_moves(board)}
                else:
                    actual=sorted(m.uci() for m in fow_moves(board))[0]
                board.push_uci(actual)
                ply+=1
                bot.observe(observation(board,color),ply)
        finally:
            bot.close()
        rows=list(map(__import__("json").loads,log.read_text().splitlines()))
        assert len(rows)==4 and all(r["move"]==r["secondOpinion"]["first"] and not r["secondOpinion"]["attempted"] for r in rows)
        checks.append(dict(color=side,plies=ply,ownMoves=[r["move"] for r in rows]))
    save(out/"wire.json",checks)


def main(plan):
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        def verify():
            for p,h in plan["hashes"].items():
                assert sha(ROOT/p)==h, p
        verify()
        archive=out/"fogitos-second-opinion-rc1.zip"
        digest=build(plan,archive)
        save(out/"archive.json",dict(sha256=digest,bytes=archive.stat().st_size,parent=plan["archiveSha256"]))
        unpack(archive,out/"package",digest)
        hw=hardware(plan["resources"],min(plan["resources"]["maximumWorkers"],len(plan["cases"])))
        save(out/"hardware.json",hw)
        wire(out/"package",plan,out)
        slots=out/"startup-slots"
        slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch(exist_ok=False)
        def play(index,lane):
            dst=out/f"case-{index:02}"
            dst.mkdir()
            private=case_from(plan,plan["cases"][index],dst)
            if private is None:
                return dict(ok=True,index=index,status="no eligible source")
            save(dst/"private.json",private)
            cmd=["taskset","-c",",".join(map(str,hw["lanes"][lane])),str(ROOT/plan["python"]),"-I","-S","-B",
                 str(Path(__file__).with_name("actor2.py")),str(out/"package"),str(dst/"private.json"),
                 str(dst/"decision.json"),str(slots)]
            with (dst/"worker.log").open("x") as log:
                subprocess.run(cmd,stdout=log,stderr=log,check=True,timeout=400)
            row=read(dst/"decision.json")
            if row["status"]!="played":
                assert row["status"]=="unsupported reconstructed belief"
                return dict(ok=True,index=index,status=row["status"],worlds=row["size"])
            op=row["opinion"]
            assert row["seconds"]<=row["budget"] and not row["uci"]["restarts"] and not row["uci"]["hardKills"]
            assert not row["error"] and (not op["attempted"] or op["usable"])
            for fen in set((row["roots"] or [])+(op.get("roots") or [])):
                board=FowBoard(fen)
                assert board.turn==(private["side"]=="white") and observation(board,board.turn)==private["observations"][-1]
                assert {m.uci() for m in fow_moves(board)}==set(row["menu"])
            return dict(ok=True,index=index,status="played",first=op["first"],other=op.get("other"),
                        switched=op["switched"],chosen=row["chosen"],usable=op.get("usable",False),
                        different=bool(op.get("usable") and op["other"]!=op["first"]),seconds=row["seconds"])
        rows=schedule(list(range(len(plan["cases"]))),hw["lanes"],play,
                      lambda r:save(out/f"finish-{r.get('index',r.get('spec'))}.json",r))
        save(out/"startup-audit.json",audit(sorted(out.glob("case-*/startup.jsonl")),2))
        verify()
        different=sum(bool(r.get("different")) for r in rows)
        switched=sum(bool(r.get("switched")) for r in rows)
        clean=len(rows)==len(plan["cases"]) and all(r["ok"] for r in rows)
        save(out/"gate.json",dict(archive=digest,clean=clean,passed=clean and different>=8 and switched>=4,
                                  different=different,switched=switched,usable=sum(bool(r.get("usable")) for r in rows),
                                  statuses=Counter(r.get("status","error") for r in rows),cases=rows))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",type=Path,required=True)
    main(read(p.parse_args().plan))
