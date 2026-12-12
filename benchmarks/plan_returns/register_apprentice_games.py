"""Pin both sealed weights and the existing release for the preregistered 16 games."""
from datetime import datetime,timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    parent=ROOT/"benchmarks/plans/private-search-apprentice-2026-11-16-v1.json"
    spec=read(parent);fit=ROOT/spec["fitOutput"]
    previous=read(ROOT/"benchmarks/plans/sketch5-terminal-plan-anchors-2026-11-16-v1.json")
    prior_source=read(ROOT/"benchmarks/plans/sketch5-elite-opening-games-2026-11-16-v1.json")
    name="sketch5-apprentice-native-games-2026-11-16-v1"
    p={k:previous[k] for k in ("python","payload","nativePython","rosterPlan")}
    p.update(id=name,output="results/"+name,resources=dict(maximumWorkers=16),registeredAt=datetime.now(timezone.utc).isoformat(),
             parent=str(parent.relative_to(ROOT)),fitReview=str((fit/"review.json").relative_to(ROOT)),runner="benchmarks/plan_returns/apprentice_games.py")
    review=read(fit/"review.json");sealed={r["arm"]:r["sha256"] for r in read(fit/"checkpoints.json")}
    assert review["checkpointHashes"]==sealed and set(sealed)=={"native-only","elite-transfer"}
    qualification="results/local-search-apprentice-wire-2026-11-16-v1/qualification.json"
    checked=read(ROOT/qualification)
    assert checked["passed"] and checked["weights"]==sealed and len(checked["wireGames"])==2
    p["models"]={arm:str((fit/(arm+".pt")).relative_to(ROOT)) for arm in sealed}
    assert all(sha(ROOT/p["models"][arm])==value for arm,value in sealed.items())
    q=read(fit/"protocol.json")
    for source in ("research/search_apprentice.py","research/joint_history_player.py","benchmarks/plan_returns/apprentice_actor.py"):
        assert q["hashes"][source]==sha(ROOT/source)
    games=[]
    for pair in range(4):
        seed=spec["liveSeedBase"]+pair
        for arm,white in (("native-only",True),("elite-transfer",False),("elite-transfer",True),("native-only",False)):
            games.append(dict(id=f"{arm}-{seed}-"+("white" if white else "black"),arm=arm,pair=pair,seed=seed,white=white))
    p["games"]=games
    names=set(k for k in prior_source["hashes"] if k.startswith(("benchmarks/","research/","scripts/","vendor/")))
    names.update((qualification,p["parent"],p["runner"],str(Path(__file__).relative_to(ROOT)),"research/search_apprentice.py",
                  "research/joint_history_player.py","research/full_menu_player.py","benchmarks/plan_returns/apprentice_actor.py"))
    p["hashes"]={k:sha(ROOT/k) for k in sorted(names)}
    p["remoteHashes"]={k:v for k,v in prior_source["remoteHashes"].items() if k.endswith("manifest.json")}
    p["remoteHashes"].update({p["models"][a]:h for a,h in sealed.items()})
    p["remoteHashes"][p["fitReview"]]=sha(fit/"review.json")
    save(ROOT/"benchmarks/plans"/(name+".json"),p)
    print(name,len(games),sealed)


if __name__=="__main__":
    with compute_slot("freeze apprentice native playing check"):
        main()
