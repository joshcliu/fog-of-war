"""Measure one-step delayed pruning after silent opponent moves during history replay."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import monotonic
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.full_history_study import SOURCE, core_checks
from benchmarks.strategic_options.sighting_study import call_kernel,digest
from benchmarks.submission_composition.study import read,save,sha

DESIGN=Path(__file__).with_name("silent_ply_pilot.json")
OUTPUT=ROOT/"results/local-silent-ply-pruning-2026-11-17-v1"
BEFORE="int limit=endpoint?maximum_roots:width;"
AFTER="""bool silent_then_own = guided && !endpoint && f.actions[i]=="-" &&
            f.views[i]==f.views[i+1] && f.actions[i+1]!="-";
        int limit=endpoint?maximum_roots:(silent_then_own?32*width:width);"""


def run_case(item):
    c,control,delayed,saved,index=item
    seed=int(digest(c["id"])[:16],16)
    budget=min(4.,c["clock"]/3)
    arms={}
    order=[("older",control),("delayed",delayed)]
    if index%2:order.reverse()
    for arm,binary in order:
        starts=[dict(fen=fen,earlier=[]) for fen in c["roots"]]
        first,boards=call_kernel(binary,c["side"],c["initial"],starts,[],True,budget-.02,seed)
        follow=[]
        for segment in c["future"]:
            if not boards:break
            report,boards=call_kernel(control,c["side"],segment,boards,[],False,.48,seed)
            follow.append(report)
        if arm=="older":
            assert first["witnesses"]==saved["initial"]["witnesses"]
            assert [r["witnesses"] for r in follow]==[r["witnesses"] for r in saved["follow"]]
        arms[arm]=dict(initial=first,follow=follow,budget=budget)
    return dict(id=c["id"],future=len(c["future"]),arms=arms)


def main():
    design=read(DESIGN)
    source=ROOT/design["cases"]
    checks=read(source/"review.json")
    assert sha(source/"cases.json")==checks["inputs"] and sha(source/"sealed.json")==checks["sealed"]
    cases=read(source/"cases.json")
    archived={r["id"]:r["arms"]["guided"] for r in read(source/"sealed.json")}
    OUTPUT.mkdir(exist_ok=False)
    save(OUTPUT/"protocol.json",dict(design=design,code=sha(Path(__file__)),kernel=sha(SOURCE),cases=checks["inputs"],
                                   sealedComparison=checks["sealed"]))
    try:
        with tempfile.TemporaryDirectory() as temp:
            temp=Path(temp);text=SOURCE.read_text()
            assert text.count(BEFORE)==1
            changed=text.replace(BEFORE,AFTER)
            patch=temp/"delayed.cpp";patch.write_text(changed)
            control,delayed=temp/"older",temp/"delayed"
            for src,exe in ((SOURCE,control),(patch,delayed)):
                subprocess.run(["c++","-std=c++17","-O3","-I",str(SOURCE.parent),str(src),"-o",str(exe)],check=True)
                core_checks(exe)
            save(OUTPUT/"build.json",dict(control=sha(control),delayed=sha(delayed),delayedSource=sha(patch)))
            with ThreadPoolExecutor(4) as pool:
                rows=list(pool.map(run_case,[(c,control,delayed,archived[c["id"]],i) for i,c in enumerate(cases)]))
        save(OUTPUT/"sealed.json",rows)
        metrics={}
        for arm in ("older","delayed"):
            obs=[r["arms"][arm] for r in rows]
            metrics[arm]=dict(initial=sum(bool(o["initial"]["endpoints"]) for o in obs),
                persistent=sum(len(o["follow"])==2 and bool(o["follow"][-1]["endpoints"]) for o in obs),
                medianSeconds=median(o["initial"]["processSeconds"] for o in obs),
                budgetErrors=sum(o["initial"]["processSeconds"]>o["budget"]+.02 or any(f["processSeconds"]>.52 for f in o["follow"]) for o in obs))
        a,b=metrics["older"],metrics["delayed"]
        eligible=b["persistent"]>=a["persistent"]+2 and b["initial"]>=a["initial"] and b["medianSeconds"]<=.25 and not (a["budgetErrors"] or b["budgetErrors"])
        save(OUTPUT/"review.json",dict(cases=len(cases),uncensored=sum(len(c["future"])==2 for c in cases),metrics=metrics,
                                     eligibleForFreshQualification=eligible,sealed=sha(OUTPUT/"sealed.json")))
        print(json.dumps(metrics),eligible)
    except BaseException as exc:
        save(OUTPUT/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    with compute_slot("test one-step delayed pruning on development private histories"):
        main()

