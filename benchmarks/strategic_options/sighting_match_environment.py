"""Replay-qualified RC1 package on fresh games with the measured per-process opponent startup setting."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.live_belief import matches
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_thp.launch import state
from benchmarks.misty_validation import audit as validation
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.strategic_options import live_sighting_study as parent
from benchmarks.strategic_options.review_sighting_player_games import search_fens
from benchmarks.strategic_options.sighting_opponent_startup import ID as readiness_id
from benchmarks.submission_composition.study import read, save, sha, unpack

ID = "sketch5-sighting-recovery-fixed-host-2026-11-17-v1"
SEED = 876171000


def build(plan, out):
    assert state()==1
    status = read(ROOT/plan["readiness"])
    assert status["passed"] and all(status["cells"][op+"/disabled"]["ready"]==8 for op in ("auxiliary","misty-resolve"))
    archive = out/parent.ARCHIVE
    shutil.copyfile(ROOT/plan["qualifiedPlayer"],archive)
    assert sha(archive)==plan["remoteHashes"][plan["qualifiedPlayer"]]
    unpack(archive,out/"sighting/package",sha(archive))
    receipt = dict(archive=sha(archive),inheritedThpDisabled=state(),readiness=status["cells"])
    save(out/"qualification.json",receipt)
    return receipt


def verify_game(replay, groups, game, specs, clock):
    with patch.object(validation,"audit_idle",parent.audit_native_idle):
        report=audited_result(replay,groups,game,specs,clock)
    frames=replay["frames"]
    side=game["color"]
    panel={}
    end=None
    cold=0
    for row in groups[0]:
        r=row["fullHistoryRecovery"]
        if r["mode"] is None:
            assert not r["witnesses"] and row["currentWorlds"]==row["mainCurrentWorlds"]
            panel={}
            continue
        assert row["mainCurrentWorlds"]==0
        begin,stop=r["fromPly"],row["ply"]
        if r["mode"]=="cold":
            assert begin==0 and not cold
            cold+=1
            panel=parent.starting_panel()
            assert r["allowedSeconds"]<=min(4.,row["inputClockSeconds"]/3)+.0001
        else:
            assert r["mode"]=="follow" and end==begin and stop==begin+2 and panel
            assert r["allowedSeconds"]<=.5001
        assert len(panel)==r["startWorlds"]
        own=[frames[t+1]["move"] if (t%2==0)==(side=="white") else "-" for t in range(begin,stop)]
        panel=parent.verify_witnesses(r,panel,[f[side] for f in frames[begin:stop+1]],own,side=="white")
        assert len(panel)==r["published"]==row["currentWorlds"]
        if panel:
            assert row["snapshot"]["coverage"]=="full-history"
            assert set(row["roots"])<=search_fens(r["witnesses"])
        end=stop
    report["inheritedThpDisabled"]=state()
    assert report["inheritedThpDisabled"]==1
    return report


def register():
    plan=read(ROOT/"benchmarks/plans"/(parent.ID+".json"))
    assert (ROOT/plan["output"]/"failure.json").is_file()
    previous=ROOT/plan["output"]
    check=read(previous/"qualification.json")
    package=str((previous/parent.ARCHIVE).relative_to(ROOT))
    assert sha(ROOT/package)==check["archive"]
    stats="results/"+readiness_id+"/review.json"
    assert read(ROOT/stats)["passed"]
    plan["remoteHashes"].update({package:check["archive"],stats:sha(ROOT/stats),
        str((previous/"qualification.json").relative_to(ROOT)):sha(previous/"qualification.json")})
    for path in (Path(__file__).resolve(),Path(__file__).with_name("sighting_opponent_startup.py"),
            Path(__file__).with_name("review_sighting_player_games.py"),ROOT/"benchmarks/misty_thp/launch.py",
            Path(__file__).with_name("review_sighting_witnesses.py")):
        plan["hashes"][str(path.relative_to(ROOT))]=sha(path)
    new=[]
    for stage,op,pairs,offset in (("safety","frozen",2,0),("safety","auxiliary",1,10),("safety","misty-resolve",1,20),
                                 ("population","frozen",12,100),("population","auxiliary",6,200),("population","misty-resolve",6,300)):
        for n in range(pairs):
            seed=SEED+offset+n
            for color in ("white","black"):
                new.append(dict(id=f"{stage}-{op}-{seed}-{color}",stage=stage,seed=seed,opponent=op,color=color,arm="sighting"))
    random.Random(SEED).shuffle(new)
    assert {g["seed"] for g in new}.isdisjoint(g["seed"] for g in plan["games"])
    assert Counter(g["opponent"] for g in new if g["stage"]=="population")=={"frozen":24,"auxiliary":12,"misty-resolve":12}
    plan.update(id=ID,output="results/"+ID,runner=str(Path(__file__).resolve().relative_to(ROOT)),games=new,
                qualifiedPlayer=package,readiness=stats,registeredAt=datetime.now(timezone.utc).isoformat(),
                environmentAmendment="Use the byte-identical RC1 ZIP, frozen opponents, independent seeds, identical clock, four shared startup slots and per-process THP-off inherited by every competitor and worker. Verify historical-opponent handshake qualification first, then eight short-clock safety games across all three rivals. The original incomplete screen and failures remain separate. Use search's canonical xfen only to compare the logged root spellings; verify the actual search representation's piece placement, turn, castling, observation and full legal move set when normalizing. Recheck exact witnesses and repetition history from the start. Original 15/24, 6/12, 6/12 and three activated games gates apply. Count all failures. No rerolls.")
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as f:
        json.dump(plan,f,indent=2);f.write("\n")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--register",action="store_true");ap.add_argument("--plan",type=Path);ap.add_argument("--game",type=int)
    args=ap.parse_args()
    if args.register:
        with compute_slot("freeze fresh player comparison on qualified opponent environment"):
            register()
    else:
        os.environ.update(OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",CUDA_VISIBLE_DEVICES="")
        plan=read(args.plan)
        assert state()==1,"entire isolated study must inherit process-local THP off"
        if args.game is None:
            matches.run(plan,args.plan.resolve(),"sighting",parent.ARCHIVE,build,lambda rows:parent.summarize(plan,rows))
        else:
            with patch.object(roster,"closed_audit",verify_game),patch.object(prior,"activation",parent.activation):
                prior.game(plan,args.game)

