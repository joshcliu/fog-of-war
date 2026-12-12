"""Count fresh-root demand on an independent panel of submitted v6 seats."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot

# All unchanged opponent seats from the 50 rebuilt-control games in the sibling scorer match.
# Use its existing independent audit, exclude arena games, split at the published four-second threshold.
PARENT=ROOT/"results/sketch5-v6-sibling-scores-matches-2026-11-21-v1"
AUDIT=ROOT/"results/local-v6-sibling-scores-2026-11-21-v1/linux-games.json"


def main():
    audit=json.loads(AUDIT.read_bytes())
    ids=sorted(r["id"] for r in audit["games"] if r["arm"]=="control" and r["stage"]=="match")
    assert len(ids)==len(set(ids))==50
    groups={"all":[],"slow":[]}
    sources=Counter()
    missing=0
    hashes={}
    for name in ids:
        folder=PARENT/"match"/name
        spec=json.loads((folder/"spec.json").read_bytes())
        side="black" if spec["color"]=="white" else "white"
        replay=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
        path=folder/(side+".jsonl.gz")
        data=path.read_bytes()
        hashes[str(path.relative_to(ROOT))]=hashlib.sha256(data).hexdigest()
        rows=[json.loads(line) for line in gzip.decompress(data).splitlines()]
        moves=[f["move"] for f in replay["frames"][1+int(side=="black")::2]]
        assert len(moves)-1<=len(rows)<=len(moves)
        missing+=len(moves)-len(rows)
        assert [r["move"] for r in rows]==moves[:len(rows)]
        for row in rows:
            sources[row["decisionSource"]]+=1
            if "pmax" not in row: continue
            assert row["rootWorlds"]==row["carriedWorlds"]-row["offPathWorlds"]+row["freshWorlds"]
            groups["all"].append(row)
            if row["beliefSeconds"]>=4: groups["slow"].append(row)
    summary={}
    for label,rows in groups.items():
        none=[r for r in rows if r["freshWorlds"]==0]
        # Once harvest finds this many current-history paths, v6's root sampler
        # requests zero additional worlds at every possible nonempty belief size.
        covered=[r for r in rows if r["carriedWorlds"]-r["offPathWorlds"]>=256]
        assert all(r["freshWorlds"]==0 for r in covered)
        summary[label]=dict(decisions=len(rows),noFresh=len(none),withFresh=len(rows)-len(none),
                            atLeast256MatchingCarried=len(covered),
                            medianFresh=median(r["freshWorlds"] for r in rows),
                            medianCarried=median(r["carriedWorlds"] for r in rows),
                            noFreshMedianConstructionSeconds=median(r["constructionSeconds"] for r in none))
    return dict(games=len(ids),splitSeconds=4,summary=summary,sources=dict(sources),missingFinal=missing,
                auditSha256=hashlib.sha256(AUDIT.read_bytes()).hexdigest(),tracePins=hashes)


if __name__=="__main__":
    with compute_slot("Unchanged v6 seats: fresh search roots versus carry on slow belief updates"):
        result=main()
        with Path(sys.argv[1]).open("x") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
        print(json.dumps(result["summary"]))
