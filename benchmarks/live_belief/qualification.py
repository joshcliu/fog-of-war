"""Record endpoint hashes with the old and disabled native modules, or validate every enabled endpoint."""
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.live_belief import panel
from benchmarks.submission_composition.study import read,save
from referee import FowBoard


def disabled(module, plan):
    origin=ROOT/plan["origin"]
    folders=[origin/s["arm"]/s["id"]/"game" for s in read(origin/"protocol.json")["games"]
             if s["arm"]=="combined" and s["stage"]=="population"]
    result=[]
    for folder,row,_ in panel.probes(folders):
        rp=read(folder/"replay.json")
        color=read(folder/"spec.json")["color"]
        side=color=="white"
        k=row["ply"]
        views=[f[color] for f in rp["frames"][k:k+3]]
        ledger=module.BoundedBelief(sorted(set(row["roots"])),side,262144,379838111)
        outputs=[]
        for d in range(2):
            ledger.append(*panel.event(views[d+1],views[d],side,row["move"] if d==0 else None))
            while not ledger.finished(): ledger.advance(.1,4096)
            assert not ledger.stats()[4] and ledger.audit_queue()
            outputs.append(sorted(ledger.get_by_index(list(range(ledger.size())))))
        result.append([folder.parent.name,k,hashlib.sha256(json.dumps(outputs).encode()).hexdigest()])
    return result


if __name__=="__main__":
    directory,plan,mode,target=sys.argv[1:]
    sys.path.insert(0,str(Path(directory).resolve()))
    import fow_rust
    res=panel.check(Path(plan),fow_rust.BoundedBelief) if mode=="live" else disabled(fow_rust,read(plan))
    save(Path(target),res)
