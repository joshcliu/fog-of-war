"""An identity/dependency cross-check on Sketch5; does not start any match or build."""
import json
from pathlib import Path
import subprocess
import sys

from comparison import admission, sha256
from runtime import BASE, HERE, LEGACY, MAIN, ZIP_HASH


def main():
    plan=json.loads((HERE / "protocol.json").read_text())
    local=HERE.parents[2] / "results/arena-route"
    audit=local / plan["stockAudit"]
    old=local / "rc21-matched-work-20261202-v1"
    if admission(audit) != plan["auditDecisionSHA256"] or list((old / "lab-build").glob("origin-*")):
        raise ValueError("Wrong source audit or earlier origin")
    chosen=json.loads((old / "manifest.json").read_text())
    for name, digest in chosen.items():
        if name.startswith(("rc21_candidate/","rc21_paired_expansion/")) and sha256(HERE.parent / name)!=digest:
            raise ValueError(("Native package changed",name))
    source_plan=json.loads((HERE.parent / "rc21_paired_expansion/protocol.json").read_text())
    files = {str(BASE / p):v for p,v in source_plan["dependencySHA256"].items()}
    files.update({str(BASE / ("release/"+name+".zip")):fp for name,fp in ZIP_HASH.items()})
    files.update({str(LEGACY / "fork_lab.py"):sha256(HERE.parent / "rc13_followup/king_correction/fork_lab.py")})
    for p in ("controller.py","family.py","snapshot.hpp"):
        rel=Path("benchmarks/v6_live_forks") / p
        files[str(MAIN / rel)]=sha256(HERE.parents[3] / "fog-of-war" / rel)
    for path, fp in files.items():
        if len(fp)!=64:
            raise ValueError(("Invalid pinned checksum",path))
    probe = """
import hashlib,json,sys,os,inspect,runpy,subprocess,zipfile
from pathlib import Path
files=FILES
out={}
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
for name,fp in files.items():
 if digest(Path(name))!=fp:raise ValueError(("Changed remote computation input",name))
out["verifiedFingerprints"]=len(files)
base=Path("/mnt/md0/jcliu/fow-arena-route")
prior=base/"runs/rc21-matched-work-20261202-v1"
assert not (prior/"closed.jsonl").exists() and not list((prior/"lab-build").glob("origin-*"))
assert not list((prior/"lab-build").glob("qual*"))
assert (prior/"lab-build/native-fixture").is_file()
v2=base/"runs/rc21-matched-work-20261202-v2"
assert not (v2/"closed.jsonl").exists() and not list((v2/"lab-build").glob("origin-*"))
assert (v2/"lab-build/qualification-black/error.json").is_file()
assert (v2/"lab-build/qualification-white/result.json").is_file()
repeat=base/"runs/rc21-fork-repeatability-20261202-v1"
for color in ("white","black"):
 assert (repeat/("serial-"+color)/"result.json").is_file()
out["reusedQualifiedBuild"]=digest(v2/"lab-build/build.json")
assert not (base/"runs"/NEWID).exists()
sys.path.insert(0,str(base/"runs/rc13-clock-validation-20261130-v1/capacity"))
from capacity import available,trial
out["python"]=str(trial.PY);out["allocator"]=str(Path(sys.modules["capacity"].__file__).resolve())
verify=r'''
from pathlib import Path
import sys,runpy,zipfile
base=Path("/mnt/md0/jcliu/fow-arena-route")
sys.path.insert(0,str(base/"runs/rc13-clock-risk-live-forks-20261130-v1/legacy"))
import fork_lab as lab
from benchmarks.v6_live_forks import controller,family
assert callable(family.clone) and callable(controller.copy_worker) and sys.version_info>=(3,10)
for name in ("v10-rc19","v11-rc12c"):
 p=base/"release"/name
 assert (p/"player.py").read_text()==lab.SOURCE
 d=runpy.run_path(str(p/"launch.py"))["DEFAULTS"]
 assert all((p/d[k]).is_file() for k in ("FOW_POLICY_FILE","FOW_BOOK_FILE") if k in d)
 with zipfile.ZipFile(p.with_suffix(".zip")) as z:
  for f in z.infolist():
   if not f.is_dir() and z.read(f)!=(p/f.filename).read_bytes():raise ValueError((name,f.filename))
 assert ((p/"bin/brain").stat().st_mode & 0o111) and ((p/"bin/stockfish14").stat().st_mode & 0o111)
assert hasattr(lab.controller.Seat,"snapshot") and hasattr(lab.controller.ChildWorker,"read")
print(sys.version.split()[0])
'''
out["workerPythonVersion"]=subprocess.check_output([str(trial.PY),"-Bc",verify],text=True).strip()
print(json.dumps(out))
""".replace("FILES",repr(files)).replace("NEWID",repr(plan["id"]))
    path = str(HERE.parent / "tools/remote.py")
    result=json.loads(subprocess.check_output([sys.executable,path,"--stdin","python3 -B -"],input=probe,text=True))
    directory=local / plan["id"]
    directory.mkdir(exist_ok=True)
    result.update(native={k:v for k,v in chosen.items() if k.startswith(("rc21_candidate/","rc21_paired_expansion/"))},
                  qualifiedGate=admission(audit),checkedFiles=files)
    with (directory / "preflight.json").open("x") as out:
        json.dump(result,out,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ("checkedFiles","native")}))


if __name__ == "__main__":
    main()
