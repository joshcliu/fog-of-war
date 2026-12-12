"""Compare a registered protocol's server-owned pins to the shared Sketch5 working copy."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[2]
READER = """
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1])
p=json.load(sys.stdin)
missing=[]
mismatch=[]
for name,digest in p.items():
    f=(root/name).resolve()
    assert f.is_relative_to(root)
    if not f.is_file():
        missing.append(name)
    else:
        h=hashlib.sha256()
        with f.open('rb') as s:
            for buf in iter(lambda:s.read(1024*1024),b''):h.update(buf)
        if h.hexdigest()!=digest:mismatch.append(name)
print(json.dumps(dict(checked=len(p),missing=missing,mismatch=mismatch)))
"""


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("plan",type=Path)
    args=ap.parse_args()
    p=json.loads(args.plan.read_bytes())
    config=json.loads((ROOT/".remote-compute.json").read_bytes())
    ssh=["ssh","-F",config["sshConfig"],"-S",config["controlSocket"],"-o","BatchMode=yes","-o","ProxyCommand=false"]
    subprocess.run([*ssh,"-O","check",config["host"]],check=True,timeout=8)
    cmd=shlex.join(["python3","-c",READER,config["root"]])
    subprocess.run([*ssh,config["host"],cmd],input=json.dumps(p["remoteHashes"]),text=True,check=True,timeout=150)
