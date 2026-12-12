"""Register the pre-qualified playing package, controls, gates and fresh paired seeds."""
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.build import ARCHIVE as PARENT_ARCHIVE
from benchmarks.king_support.playing_build import ARCHIVE, NAME, compose
from benchmarks.submission_composition.study import read, sha

ID="sketch5-king-support-games-2026-11-17-rc1"
COST="sketch5-king-support-presearch-2026-11-17-v2"


def register():
    parent_path=Path("benchmarks/plans/sketch5-king-posterior-games-2026-11-17-rc1.json")
    parent=read(ROOT/parent_path)
    cost=Path("results")/COST
    assert read(ROOT/cost/"review.json")["passed"]
    archive_path=Path(parent["output"])/PARENT_ARCHIVE
    assert sha(ROOT/archive_path)==parent["expectedArchive"]
    local=ROOT/"dist"/ARCHIVE
    frozen=compose(ROOT/archive_path,local)
    fixture=cost/"private-00.json"
    old=parent["archives"]["release"]
    hashes=dict(parent["hashes"])
    sources=[parent_path, Path("benchmarks/plans")/(COST+".json"),
             *(Path("benchmarks/king_support")/n for n in
               ("playing.py","playing_build.py","playing_probe.py","register_games.py","proposal.py","games.py","v5_cost.py")),
             Path("benchmarks/private_danger/histogram.py")]
    hashes.update({str(s):sha(ROOT/s) for s in sources})
    remote={str(f):sha(ROOT/f) for f in (old,archive_path,fixture,cost/"review.json",cost/"case-00.json")}
    games=[]
    for op,stage,base,arms in (("frozen","safety",729117101,["support"]),
                               ("frozen","population",729117201,["support","rerank"]),
                               ("auxiliary","population",729117301,["support","release"]),
                               ("misty-opening","population",729117401,["support","release"])):
        for arm in arms:
            for seed in range(base,base+(4 if stage=="safety" else 12)):
                for color in ("black","white"):
                    games.append(dict(id=f"{arm}-{stage}-{op}-{seed}-{color}",stage=stage,arm=arm,opponent=op,seed=seed,color=color))
    seeds={g["seed"] for g in games}
    for file in (ROOT/"benchmarks/plans").glob("*.json"):
        with file.open() as h:
            contents=h.read()
        if "729117" in contents:
            prev=json.loads(contents)
            if isinstance(prev,dict):
                assert not any(isinstance(g,dict) and g.get("seed") in seeds for g in prev.get("games",[]))
    random.Random(729117501).shuffle(games)
    plan={k:parent[k] for k in ("resources","clocks","maxGameSeconds","wallSeconds","python","rosterPlan")}
    plan.update(id=ID,registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+ID,
                runner="benchmarks/king_support/games.py",wireSeed=729117601,
                fixture=str(fixture),archives=dict(release=old,rerank=str(archive_path)),
                labels=dict(support=NAME,release=parent["labels"]["release"],rerank=parent["labels"]["posterior"]),
                expectedArchive=frozen,hashes=hashes,remoteHashes=remote,games=games,
                intervention="Frozen King Posterior with 32 physical boards proposed from up to 1000, one representative per enemy king location if possible and remaining slots allocated by posterior. Pass exact represented posterior mass once through CFR. Existing safety/commit evaluations retain their ordinary samples. At less than 100 ms of remaining search or more than 40 ms selection cost, use the parent draw. No other change.",
                gate="8 short clock games then all 144 normal games, zero forfeits and clean provenance. At least 4 activated normal games, 15/24 direct against frozen v5, at least as many points as ordinary reranking against v5 on matched seeds; at least 12/24 each against Auxiliary Recovery and Misty Opening and at least the sum of frozen v5 on those matched opponents. Then independent confirmation with newly frozen seeds, no promotion here. Count failures. No replacements.")
    assert len(games)==len({g["id"] for g in games})==152
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as f:
        json.dump(plan,f,indent=2);f.write("\n")
    print(ID, frozen)


if __name__=="__main__":
    with compute_slot("register qualified 32-root King Support challenger and matched controls"):
        register()
