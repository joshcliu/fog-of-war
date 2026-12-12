"""Amend the qualification fixtures only. Keep the original field runner and panel."""
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_matched_width import study
from benchmarks.v8_wide_deep_forks import lanes

base, live, shared, batch, forks = study.base, study.live, study.shared, study.batch, study.forks


def qualify(p,dest):
    case = base.parent.example(p)
    def reference_trace(folder):
        with ExitStack() as scope:
            _,_,rows=forks.replay_private_prefix(p,case,ROOT/folder/"brain",4,scope)
            return rows
    assert reference_trace(p["frozenExperiment"]) == reference_trace(p["baseLaboratory"])
    checks={}
    for side,name in enumerate(("white","black")):
        binaries=[p["archivedWorkers"][name],p["output"]+"/"+name+"/brain"]
        study.check_native(name, [(ROOT/f,ROOT/p["stockfish"],study.environment(side)) for f in binaries])
        replay=json.load(gzip.open(ROOT/p["widthFixtures"][name]))
        moves=[f["move"] for f in replay["frames"][1:]]
        with ExitStack() as scope:
            seats=study.seats_for(p,dict(seed=p["qualificationSeed"],side=side),scope,rounds=4)
            game=live.Game()
            for move in moves:
                assert seats[game.seat].gen.send("prefix "+move) is None
                row,early=live.decide(game,seats)
                assert not early and row["move"]==move and not live.commit(game,row)
            assert game.seat==side
            votes,signature=study.paired(game,seats[side],p["qualificationSeed"]+side,True)
            checks[name]={w:v["rootWorlds"] for w,v in votes.items()}
            shared.save(dest/(name+".json"),dict(votes=votes,signature=signature))
    assert any(x[256]>x[32] for x in checks.values()),checks
    return dict(frozenParity=True,rc4Parity=True,sameWidthRepeat=True,roots=checks)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(plan["id"]),patch.object(batch.method,"build",study.builder.build), \
             patch.object(batch,"__file__",__file__),patch.object(batch,"summarize",study.summarize), \
             patch.object(shared.bounded,"run_logged",lanes.run_logged):
            batch.run(plan,path,out)
    else:
        base.parent.configure(plan)
        stage,index=sys.argv[2],int(sys.argv[3])
        dest=out/stage/str(index)
        shared.save(dest/"receipt.json",qualify(plan,dest) if stage=="qualification" else study.origin(plan,index,dest))
