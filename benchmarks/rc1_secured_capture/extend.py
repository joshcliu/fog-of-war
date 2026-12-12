"""Outcome-blind enrollment amendment. The original 36 packets remain byte-equivalent."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.rc1_secured_capture.prepare import private_cases,read,save,sha

def main(path):
    p=read(path);base=read(ROOT/p["base"])
    old=read(ROOT/base["packets"]);meta=read(ROOT/base["labelsSource"])
    wanted={"Greek Gift","Farsight"};assert not wanted.intersection(r["team"] for r in meta)
    # Within the new cohort there are no other eligible actors. Filter the final pool
    # before round-robin selection so an incidental opponent cannot consume a slot.
    combined=read(ROOT/base["exclude"])+[dict(r,panel="public",id=r["game"]) for r in meta]
    exclude=ROOT/p["extensionExclude"]; save(exclude,combined)
    eligible=ROOT/"results/local-rc1-secured-capture-v2-teams-2026-11-19.json"
    snapshot=read(ROOT/p["ranking"])
    save(eligible,dict(players=[r for r in snapshot["players"][:5] if r["name"] in wanted],
                       source=sha(ROOT/p["ranking"])))
    added,refs=private_cases(dict(p,exclude=p["extensionExclude"],ranking=str(eligible.relative_to(ROOT))))
    assert all(r["team"] in wanted for r in refs)
    cases=old+added;origins=meta+refs
    assert len({r["id"] for r in cases})==len(cases)==len({r["opening"] for r in origins})
    save(ROOT/p["packets"],cases);save(ROOT/p["labelsSource"],origins)
    p["hashes"][p["packets"]]=sha(ROOT/p["packets"])
    p["localSourceDigests"]={k:sha(ROOT/k) for k in (p["manifest"],p["ranking"],p["labelsSource"],p["base"],p["extensionExclude"])}
    path.write_text(json.dumps(p,indent=2)+"\n");print("Frozen",len(cases),"including",len(added),"additional cases.")
if __name__=="__main__":main(Path(sys.argv[1]))
