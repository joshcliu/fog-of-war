"""Use separate leased Linux lanes for the four fixed-work repeatability controls."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

HERE=Path(__file__).resolve().parent
ID="rc21-fork-repeatability-20261202-v1"
DRIVER="""
import json,sys,time,subprocess
from pathlib import Path
base=Path('/mnt/md0/jcliu/fow-arena-route')
sys.path.insert(0,str(base/'runs/rc13-clock-validation-20261130-v1/capacity'))
from capacity import available,trial
here=Path.cwd()
jobs=[(p,c) for p in ('serial','legacy') for c in ('black','white')]
slots=[]
while not slots:
 slots=available(4,[])
 if not slots:time.sleep(15)
out=[]
try:
 while jobs:
  run=[]
  for lane,handles in slots:
   if not jobs:break
   p,c=jobs.pop(0);args=[str(trial.PY),'-Bu',here/'repeatability.py',p,c]
   with (here/(p+'-'+c+'.log')).open('x') as log:
    run.append((p,c,subprocess.Popen(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',*args],stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(f.fileno() for f in handles))))
  out.extend((p,c,proc.wait()) for p,c,proc in run)
finally:
 for _,handles in slots:
  for f in handles:f.close()
with (here/'complete.json').open('x') as f:json.dump(out,f)
"""


def main():
    files={name:(HERE/name).read_bytes() for name in ("repeatability.py","comparison.py","lab.py","runtime.py")}
    files["twins.py"]=DRIVER.encode()
    manifest={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
    files["manifest.json"]=json.dumps(manifest).encode()
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w:gz") as tar:
        for k,v in files.items():
            row=tarfile.TarInfo(k);row.size=len(v);tar.addfile(row,io.BytesIO(v))
    dest=HERE.parents[2]/"results/arena-route"/ID
    dest.mkdir(exist_ok=False)
    remote="/mnt/md0/jcliu/fow-arena-route/runs/"+ID
    cmd="umask 077 && mkdir "+remote+" && cd "+remote+" && tar xzf - && sh -c "+shlex.quote("nohup python3 -Bu twins.py </dev/null >controller.log 2>&1 & echo $!")
    pid=int(subprocess.check_output([sys.executable,HERE.parent/"tools/remote.py","--stdin",cmd],input=buf.getvalue()))
    (dest/"dispatch.json").write_text(json.dumps(dict(pid=pid,files=manifest,originalStudy="rc21-matched-work-20261202-v2"),indent=2))
    print(ID,pid)

if __name__=="__main__":
    main()
