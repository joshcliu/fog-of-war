"""Send sealed, immutable inputs and start a single qualification-gated study."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent
RESULT=HERE.parents[2]/"results/arena-route"
P=json.loads((HERE/"protocol.json").read_text())
inputs={n:(HERE/n).read_bytes() for n in ("protocol.json","lab.py","study.py","grade.py")}
rank=RESULT/"rc18-rd8-root-action-values-20261202-v1"
inputs.update({
    "roots.tsv":(RESULT/"rc18-quiet-frontier-20261202-v1/private-two-case-highwork-v1/333-candidate/roots.tsv").read_bytes(),
    "ranking.json":(rank/"decision.json").read_bytes(),"model-analysis.json":(rank/"analysis.json").read_bytes(),
    "witnesses.json":(RESULT/"rc18-rd8-paths-20261202-v1/witnesses.json").read_bytes()})
manifest={k:hashlib.sha256(v).hexdigest() for k,v in inputs.items()}
inputs["manifest.json"]=json.dumps(manifest,indent=2).encode()
local=RESULT/P["id"];local.mkdir(exist_ok=True)
if (local/"dispatch.json").exists():raise RuntimeError("Already dispatched")
buf=io.BytesIO()
with tarfile.open(fileobj=buf,mode="w:gz") as tar:
    for n,body in inputs.items():
        info=tarfile.TarInfo(n);info.size=len(body)
        tar.addfile(info,io.BytesIO(body))
target="/mnt/md0/jcliu/fow-arena-route/runs/"+P["id"]
command="umask 077 && mkdir "+shlex.quote(target)+" && cd "+shlex.quote(target)+" && tar xzf - && sh -c "+shlex.quote("nohup python3 -Bu study.py </dev/null > controller.log 2>&1 & echo $!")
pid=int(subprocess.check_output(["python3",HERE.parent/"tools/remote.py","--stdin",command],input=buf.getvalue()))
with (local/"dispatch.json").open("x") as f:json.dump(dict(pid=pid,remote=target,inputs=manifest),f,indent=2)
print(P["id"],pid)
