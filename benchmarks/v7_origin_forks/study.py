"""Play two legal decisions to terminal from the same frozen-v7 reconstructed state."""
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import expert_choice_study as paired


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible(folder,spec):
    # Select entirely from the focal private search log; outcomes do not enter eligibility.
    with gzip.open(folder/(spec["color"]+".jsonl.gz"),"rt") as f:
        for t in map(json.loads,f):
            if t["decisionSource"]!="search" or not t["originConflict"]:
                continue
            if t["carryOriginVerified"]==0 or t["freshOriginVerified"]==0:
                continue
            if t["originPolicyLeader"]==t["move"]:
                continue
            ply=2*(t["decision"]-1)+int(spec["color"]=="black")
            if 4<=ply<=49:
                return ply,t


def enrollment(plan):
    src=ROOT/plan["parentStudy"]
    assert hash_file(src/"protocol.json")==plan["parentProtocolHash"]
    assert paired.read(src/"result.json")["games"]==300
    plan_parent=paired.read(src/"protocol.json")
    seeds=list(range(plan_parent["firstSeed"],plan_parent["firstSeed"]+len(plan_parent["openings"])))
    seeds.sort(key=lambda n:hashlib.sha256(("origin-action-forks-v1/"+str(n)).encode()).hexdigest())
    cases=[]
    for j,side in enumerate(("white","black")):
        picked=0
        for seed in seeds[j::2]:
            path=src/"match"/f"v7-{seed}-origin-{side}"
            spec=paired.read(path/"spec.json")
            found=eligible(path,spec)
            if found is None:
                continue
            ply,t=found
            with gzip.open(path/"replay.json.gz","rt") as f:
                frames=json.load(f)["frames"]
            assert frames[ply]["ply"]==ply and frames[ply+1]["move"]==t["move"]
            index=len(cases)
            cases.append(dict(id=spec["id"],side=side,ply=ply,native=t["originPolicyLeader"],expert=t["move"],
                              carry=t["carryOriginMove"],fresh=t["freshOriginMove"],
                              prefix=frames[:ply+1],postDecisionClocks=frames[ply+1]["clocks"],
                              futureSeeds=[plan["firstSeed"]+index*16,plan["firstSeed"]+index*16+8],
                              sourceLogSha256=hash_file(path/(side+".jsonl.gz")),sourceReplaySha256=hash_file(path/"replay.json.gz")))
            picked+=1
            if picked==12:
                break
    assert len({r["id"].split("-")[1] for r in cases})==len(cases)
    return cases


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=paired.read(path)
    out=ROOT/plan["output"]
    roster=out.parent/(out.name+"-enrollment.json")
    if len(sys.argv)==2:
        with paired.compute_slot(plan["id"]):
            for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
                assert hash_file(ROOT/name)==pin, name
            cases=enrollment(plan)
            with roster.open("x") as f:
                json.dump(cases,f)
            if len(cases)!=24:
                out.mkdir(exist_ok=False)
                paired.shared.save(out/"protocol.json",plan)
                paired.shared.save(out/"result.json",dict(status="insufficient eligible decisions",eligible=len(cases)))
            else:
                with patch.object(paired,"__file__",__file__):
                    paired.run(plan,path,cases)
            # Keep the sealed roster alongside the terminal evidence for ordinary result fetches.
            roster.rename(out/"selected.json")
    else:
        stage,index=sys.argv[2],int(sys.argv[3])
        assert stage in ("qualification","forks")
        dest=out/stage/str(index)
        cases=paired.read(roster)
        paired.shared.save(dest/"receipt.json",paired.worker(plan,cases[index],index,stage=="qualification",dest))
