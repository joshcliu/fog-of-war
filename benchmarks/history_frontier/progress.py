"""Read only this registered Sketch5 run, including partial failures and the build log tail."""
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import remote_compute

READER=r"""
import json,pathlib,sys
root=pathlib.Path(sys.argv[1]); job=sys.argv[2]
out=root/"results"/job; folder=root/"results/remote-jobs"/job
def read(p): return json.loads(p.read_text()) if p.exists() else None
state=read(folder/"state.json") or {}
pid=state.get("pid",0); p=pathlib.Path(f"/proc/{pid}/cmdline")
try: cmd=p.read_bytes().split(b"\0")
except FileNotFoundError: cmd=[]
progress=read(out/"progress.json")
failures=[]
for path in out.glob("*/*/stderr.txt"):
 if path.stat().st_size:
  failures.append([path.parent.name,path.read_text(errors="replace")[-600:]])
paths=sorted(out.glob("*/*/game/summary.json"))
print(json.dumps(dict(status=state.get("status"),verifiedLive=job.encode() in cmd and b"worker" in cmd,
 progress=progress,qualified=(out/"qualification.json").is_file(),closedGames=len(paths),
 lanes=len((read(out/"hardware.json") or {}).get("lanes",[])),problems=failures[:4],
 failure=read(out/"failure.json"),results=read(out/"review.json"),
 runLog=(folder/"run.log").read_text()[-950:] if (folder/"run.log").is_file() else "",
 buildLog=(root/".build"/job/"build.log").read_text(errors="replace")[-400:] if (root/".build"/job/"build.log").is_file() else "")))
"""
if __name__=="__main__":
    cfg=json.loads(remote_compute.CONFIG.read_text())
    args=["ssh","-F",cfg["sshConfig"],"-S",cfg["controlSocket"],"-o","BatchMode=yes","-o","ProxyCommand=false"]
    subprocess.run([*args,"-O","check",cfg["host"]],check=True,timeout=8)
    job=sys.argv[1] if len(sys.argv)==2 else "sketch5-history-frontier-factorial-2026-11-17-v1"
    assert job.startswith("sketch5-history-frontier-factorial-") and job.replace("-","").isalnum()
    subprocess.run([*args,cfg["host"],shlex.join(["python3","-c",READER,cfg["root"],job])],check=True,timeout=20)
