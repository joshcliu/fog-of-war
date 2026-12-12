"""Grade context compression against the archived ordered full-board fingerprints."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.v6_compact_reserve.study import ROOT, transcript


def run(path):
    p=read(path)
    for n,h in p["pins"].items():
        if sha(ROOT/n)!=h:raise ValueError(n)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        public=read(ROOT/p["prior"]/"protocol.json")
        previous=[json.loads(s) for s in (ROOT/p["prior"]/"closed.jsonl").read_text().splitlines()]
        binary=out/"codec"
        subprocess.run(["c++","-std=c++17","-O3","-I",str((ROOT/public["base"]).parent),
                        str(Path(__file__).with_suffix(".cpp")),"-o",binary],check=True)
        fixture=int(subprocess.check_output([binary,"fixture"],text=True))
        assert fixture>=64
        rows=[]
        for c in public["cases"]:
            with tempfile.TemporaryDirectory() as tmp:
                stream=Path(tmp)/"boards.bin"
                subprocess.run([ROOT/p["prior"]/"probe","packed",c["side"],str(c["salt"]),str(public["cap"]),
                                str(public["larger"]),stream],input=transcript(c),text=True,capture_output=True,check=True)
                expected={r["allSha256"] for r in previous if r["origin"]==c["id"] and r["name"] in ("B1","B2")}
                assert len(expected)==1 and sha(stream) in expected
                row=json.loads(subprocess.check_output([binary,c["side"],stream],text=True))
                row["id"]=c["id"]
                rows.append(row)
                save(out/(c["id"]+".json"),row)
                print("closed",c["id"],flush=True)
        passed=all(r["newBytes"]/r["oldBytes"]<=.50 and r["newPackSeconds"]<=.150 and
                   r["newDecodeHashSeconds"]<=.100 for r in rows)
        save(out/"summary.json",dict(engineeringGate=passed,fixtureStates=fixture,boards=sum(r["boards"] for r in rows),
            sha256=sha(binary),cases=rows,scope="Stored reserve bytes and isolated pack/random-read timings. Peak player memory and full update/restore time remain to be measured."))
    except BaseException as e:
        save(out/"failure.json",dict(error=repr(e)))
        raise


if __name__=="__main__":
    with compute_slot("Context-relative board codec on four archived overflows"):
        run(Path(sys.argv[1]))
