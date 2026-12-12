"""Recover only the never-started end of the shared-reply panel."""
import hashlib
import json
from pathlib import Path
from benchmarks.v8_shared_replies.register import JOB as PARENT, ROOT, PLANS
HERE=Path(__file__).resolve().parent
JOB="sketch5-v8-shared-replies-remainder-2026-11-27-v1"


def register():
    path=PLANS/(PARENT+".json")
    plan=json.loads(path.read_bytes())
    source=plan["output"]
    for p in (path,HERE/"register.py",HERE/"study.py"):
        plan["hashes"][str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    plan.update(id=JOB,queuedAfter=PARENT,output="results/"+JOB,runner="benchmarks/v8_shared_remainder/study.py",
                segmentOne=source,allowedIndices=[62,63],
                amendment="Origin 46 crossed the unchanged 24 GiB family safety limit, with 252443 searched roots at the origin. Keep the missed outcome unknown. Original scheduler stopped new admissions. Inspect its final ledger under the lock. Run only indices 62 and 63 if never started, using original clocks, work, hash-verified actors and safeguards. All prior exclusions, completed and crashed fixtures are ineligible. Report observed points separately; bound the primary delta and its paired interval by worst/best possible outcomes on missing families. The infrastructure gate remains failed.")
    with (PLANS/(JOB+".json")).open("x") as f:
        json.dump(plan,f,indent=2); f.write("\n")


if __name__=="__main__":register()

