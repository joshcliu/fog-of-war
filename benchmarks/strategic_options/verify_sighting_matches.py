"""Independent clock, input, launch and witness checks on a completed sighting-player comparison."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as audit_admission
from benchmarks.live_belief.study import audited_result
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_validation import audit as validation
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.strategic_options.live_sighting_study import ARCHIVE, audit_native_idle, activation, summarize
from benchmarks.strategic_options.review_sighting_player_games import review_game
from benchmarks.submission_composition.study import read, save, sha


def review(folder, output):
    plan=read(folder/"protocol.json")
    assert read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))==plan
    official=read(folder/"review.json")
    assert sha(folder/ARCHIVE)==official["archive"]==read(folder/"qualification.json")["archive"]
    pins=read(folder/"pins.json")
    available=0
    missing=[]
    for file, digest in pins.items():
        path=ROOT/file
        if not path.is_file():
            missing.append(file)
            continue
        assert sha(path)==digest,file
        available+=1
    roster=read(folder/"roster.json")
    starts=audit_admission(sorted(folder.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
    assert starts["initializations"]==2*len(plan["games"]) and all(x["error"] is None for x in starts["intervals"])
    scores=defaultdict(dict)
    cells=defaultdict(Counter)
    games=[]
    analysis=[]
    for g in plan["games"]:
        directory=folder/g["arm"]/g["id"]/"game"
        result=read(directory/"summary.json")
        replay=read(directory/"replay.json")
        assert read(directory/"spec.json")==g and all(result[k]==v for k,v in g.items())
        assert not result["failure"] and replay["reason"]!="Move limit reached"
        spec=roster["bots"][g["opponent"]]
        rows=[metrics(directory/(s+".jsonl")) for s in ("candidate","opponent")]
        with patch.object(validation,"audit_idle",audit_native_idle):
            checked=audited_result(replay,rows,result,[roster["bots"]["candidate"],spec],plan["clocks"][g["stage"]])
        recorded=read(directory/"audit.json")
        assert checked["retainedDeadlineEvents"]==recorded["retainedDeadlineEvents"]
        assert recorded["inheritedThpDisabled"]==1
        audit_startup(replay)
        assert read(directory/"activation.json")==activation(rows[0],"sighting")
        startup=read(directory/"candidate.launch.json")
        assert startup["candidate"]==plan["labels"]["sighting"] and startup["isolated"] and not startup["globalSitePackages"]
        assert startup["featureFlags"]==["FOW_EQ_SEED_ONCE=1","FOW_EQ_CF_REACH=1"]
        assert startup["thp"]["initialState"]==1 and startup["thp"]["finalState"]==1
        if g["opponent"]=="frozen":
            other=read(directory/"opponent.launch.json")
            assert other["candidate"]==plan["labels"]["release"] and other["thp"]["initialState"]==1
            activation(rows[1],"release")
        assert all(r["arenaLogging"]["droppedRecords"]==0 and r["arenaLogging"]["seconds"]<.05 for r in rows[0])
        controls=read(directory/"isolation.json")
        frozen=[c for c in controls if c["operation"]=="freeze"]
        assert frozen and all(c["sampledRssBytes"]<plan["resources"]["rssGateGiB"]*1024**3 for c in frozen)
        assert all(all("T" in p["state"] or "Z" in p["state"] for p in c["processes"]) for c in frozen)
        analysis.append(review_game(directory,g))
        games.append(result)
        cell=cells[g["stage"]+"/"+g["opponent"]]
        cell["games"]+=1
        cell["points"]+=result["score"]
        cell[{0:"losses",.5:"draws",1:"wins"}[result["score"]]]+=1
        if g["stage"]=="population":
            key=g["seed"],g["color"]
            assert key not in scores[g["opponent"]]
            scores[g["opponent"]][key]=result["score"]
    expected=summarize(plan,games)
    assert all(official[k]==v for k,v in expected.items())
    intervals={}
    for op, cell in scores.items():
        seeds={s for s,c in cell}
        assert len(cell)==2*len(seeds) and all((s,c) in cell for s in seeds for c in ("white","black"))
        intervals[op]=interval({s:(cell[s,"white"]+cell[s,"black"])/2 for s in seeds})
    output.mkdir(exist_ok=False)
    record=dict(passed=True,games=len(games),starts=starts["initializations"],availableFilesVerified=available,
        remoteOnlyFiles=missing,archive=official["archive"],cells=cells,intervals=intervals,
        eligibleForConfirmation=expected["eligibleForConfirmation"],mechanism=expected["recoveredSearchGames"],replays=analysis)
    save(output/"review.json",record)
    print({k:record[k] for k in ("passed","games","starts","availableFilesVerified","cells","intervals","eligibleForConfirmation","mechanism")})


if __name__=="__main__":
    with compute_slot("independently check complete sighting-recovery games, clocks and all witnesses"):
        review(Path(sys.argv[1]),Path(sys.argv[2]))

