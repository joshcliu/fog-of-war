"""Certify the value of changing v6's final root policy on its archived private trees."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
import gzip
import json
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_solver_frontier.study import policy as reference_policy
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent
REFERENCE = ROOT / "benchmarks/rc1_root_response/probe.cpp"


def build(parent, out):
    source = REFERENCE.read_text().split("void print_response(",1)[0]
    source = replace(source, "const Vec& root_policy, size_t weighting) const",
                     "const Vec& root_policy, size_t weighting, std::array<Vec,2>* cut=nullptr) const")
    source = replace(source, "        Triple sum{};", """        if(cut) {
            for(auto& values:*cut)values.assign(root_policy.size(),0.);
            for(size_t i=0;i<mass.size();++i){
                const auto& root=visits[i];
                if(root.node->children.size()!=root_policy.size())throw std::runtime_error("Root menu mismatch");
                for(size_t a=0;a<root_policy.size();++a){
                    const auto& child=utility[root.first_child+a];
                    for(size_t j:{0,1})(*cut)[j][a]+=mass[i]*child[j];
                }
            }
        }
        Triple sum{};""")
    (out/"response.hpp").write_text(source)
    subprocess.run(["c++","-std=c++17","-pthread","-O3","-I",str(out),"-I",str(parent/"sources"),
                    str(HERE/"commitment.cpp"),"-o",str(out/"probe")],check=True)
    subprocess.run([out/"probe"],check=True)


def inspect(case, parent, out):
    folder = parent / (case["panel"]+"-"+str(case["family"]))
    source = folder/"frontier.txt.gz"
    reference=reference_policy(folder/"warm")
    with TemporaryDirectory() as tmp:
        restored=Path(tmp)/"snapshot"
        with gzip.open(source,"rb") as inp, restored.open("wb") as dest:
            shutil.copyfileobj(inp,dest)
        snapshot=sha(restored)
        assert snapshot==json.loads((folder/"report.json").read_text())["snapshot"]
        result=subprocess.run([out/"probe",restored],text=True,capture_output=True,timeout=180,check=True)
    policies={64:{},256:{}}
    values={}
    for line in result.stdout.splitlines():
        name,*fields=line.split()
        if name=="fit":
            margin,upper,steps,seconds=map(float,fields)
            assert upper>=margin-1e-7 and 1<=steps<=64
        elif name=="move":
            stage=int(fields[0]);move=fields[1];raw,played,candidate=map(float,fields[2:])
            assert abs(raw-reference[stage]["raw"][move])<1e-10 and abs(played-reference[stage]["play"][move])<1e-10
            policies[stage][move]=candidate
        elif name=="values":
            stage,k=map(int,fields[:2])
            av,ab,bv,bb=map(float,fields[2:])
            values.setdefault(str(stage),{})[("gadget","prior")[k]]=dict(ordinaryDelta=bv-av,bestReplyDelta=bb-ab)
        else:
            raise ValueError(line)
    assert policies[64]==policies[256] and set(policies[64])==set(reference[64]["play"])
    assert abs(sum(policies[64].values())-1)<1e-8 and min(policies[64].values())>=0
    certified=min(min(r["ordinaryDelta"]+.02,r["bestReplyDelta"]) for r in values["64"].values())
    assert abs(certified-(margin if margin>=.01 else 0))<1e-8
    native=reference[64]["play"]
    return dict(panel=case["panel"],family=case["family"],snapshot=snapshot,margin=margin,upper=upper,
                eligible=margin>=.01,steps=int(steps),seconds=seconds,native=native,proposed=policies[64],
                actionMassMoved=sum(abs(native[k]-v) for k,v in policies[64].items())/2,values=values)


def run(path):
    plan=json.loads(path.read_text())
    parent=ROOT/plan["parent"];out=ROOT/plan["output"]
    for name,digest in plan["pins"].items():
        if sha(ROOT/name)!=digest:raise ValueError(name)
    manifest=json.loads((parent/"build.json").read_bytes())
    for name,digest in manifest["sources"].items():
        assert sha(parent/"sources"/name)==digest
    cases=json.loads((parent/"selection.json").read_text())
    assert len(cases)==12
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(parent,out)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda case:inspect(case,parent,out),cases))
        save(out/"decisions.json",rows)
        panels={}
        for label in ("all","submitted","weighted"):
            rs=[r for r in rows if label=="all" or r["panel"]==label]
            assert rs
            panels[label]={w:{field:mean(r["values"]["256"][w][field] for r in rs)
                for field in ("ordinaryDelta","bestReplyDelta")} for w in ("gadget","prior")}
        n=sum(r["eligible"] for r in rows)
        qualified=(n>=3 and all(x["bestReplyDelta"]>=.01 and x["ordinaryDelta"]>=-.02 for x in panels["all"].values())
                   and all(x["bestReplyDelta"]>0 for k in ("submitted","weighted") for x in panels[k].values()))
        save(out/"summary.json",dict(cases=len(rows),eligible=n,certifiedBelowThreshold=sum(r["upper"]<.01 for r in rows),
             unresolved=sum(r["margin"]<.01<=r["upper"] for r in rows),panels=panels,passed=qualified,
             medianSeconds=median(r["seconds"] for r in rows),binarySha256=sha(out/"probe"),decisionsSha256=sha(out/"decisions.json")))
    except BaseException as error:
        save(out/"failure.json",dict(error=repr(error)))
        raise


if __name__=="__main__":
    with compute_slot("v6 finite-tree root commitment"):
        run(Path(sys.argv[1]).resolve())
