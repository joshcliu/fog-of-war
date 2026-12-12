"""Recompute the native hidden-history comparison from fetched referee and private wire records."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.hidden_twin_returns import audit
from benchmarks.submission_composition.study import read,save,sha


def verify(path):
    plan=read(path)
    out=ROOT/plan["output"]
    assert read(out/"protocol.json")==plan
    pins=read(out/"pins.json")
    for key,digest in {**plan["hashes"],**plan["remoteHashes"]}.items():
        assert pins[key]==digest,key
    local={name:digest for name,digest in pins.items() if (ROOT/name).is_file()}
    for name,digest in local.items():
        assert sha(ROOT/name)==digest,name
    results=audit(plan,out)
    assert json.loads(json.dumps(results))==read(out/"review.json")
    record=dict(protocol=sha(path),audit=sha(Path(__file__)),remotePins=len(pins),localPins=len(local),
                comparison=sha(out/"review.json"),**{k:v for k,v in results.items() if k!="byFamily"})
    dest=out/"independent-review.json"
    if dest.exists():
        assert read(dest)==record
    else:
        save(dest,record)
    print(json.dumps(record))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--plan",type=Path,required=True)
    args=cli.parse_args()
    with compute_slot("independent hidden-history return audit"):
        verify(args.plan)
