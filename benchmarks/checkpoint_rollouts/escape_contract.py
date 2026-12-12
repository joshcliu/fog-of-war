"""Replay archived private inputs directly through both packaged policies."""
import hashlib
import json
from pathlib import Path
import sys
import time
import types
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def module(z,name):
    data=z.read(name+".py")
    assert hashlib.sha256(data).hexdigest()==read_manifest(z)[name+".py"]["sha256"]
    item=types.ModuleType(name)
    exec(compile(data,name+".py","exec"),item.__dict__)
    return item


def read_manifest(z):
    return json.loads(z.read("package-manifest.json"))["files"]


def qualify():
    outputs=[]
    choices=read(ROOT/"results/local-king-escape-2026-11-14-rc1/choices.json")
    origins=read(ROOT/"results/local-survival-archive-expansion-2026-11-14-v1/parents.json")
    for p in ("dist/fogitos-king-escape-rc1.zip","dist/fogitos-king-escape-verified-rc2.zip"):
        second="verified" in p
        recorded=[]
        with zipfile.ZipFile(ROOT/p) as z:
            policy=module(z,"escape_policy")
            if second:
                verifier=module(z,"verified_escape_policy")
                choose=lambda *args: verifier.verified(*args,policy)
            else:
                choose=policy.compare
            for c,r in zip(choices,origins,strict=True):
                source=("sketch5-recovery-confirmation-2026-11-13-v1" if r["opponent"]=="streaming-recovery"
                        else "sketch5-private-openings-2026-11-14-v1")
                folder=ROOT/"results"/source/r["game"]/"game"
                t,=[f for f in folder.glob("*.jsonl") if sha(f)==r["traceSha"]]
                row,=[v for v in map(json.loads,t.read_text().splitlines()) if v["ply"]==r["ply"]]
                side=r["side"]=="white"
                view=r["privateHistory"]["observations"][-1]
                b=next(FowBoard(f) for f in row["roots"] if observation(FowBoard(f),side)==view)
                menu={m.uci() for m in fow_moves(b)}
                args=(row,view,menu,side,r["seed"])
                expired=choose(*args,0.)
                assert not expired["applied"] and not expired["recommended"] and expired["pairedRoots"]==0
                stale=dict(row,digest="different")
                assert choose(stale,view,menu,side,r["seed"],float("inf")) is None
                start=time.monotonic()
                note=choose(*args,float("inf"))
                duration=time.monotonic()-start
                assert note["alternative"] in menu and note["original"] in menu
                if not second:
                    assert note==c["note"]
                elif note["recommended"]:
                    assert c["note"]["recommended"] and len(note["validationGains"])==8
                recorded.append(dict(parent=c["parent"],choice=note,seconds=duration))
        outputs.append(dict(archive=p,sha256=sha(ROOT/p),rows=recorded))
    save(ROOT/"results/local-king-escape-rc1-rc2-contract.json",outputs)
    for arm in outputs:
        times=sorted(row["seconds"] for row in arm["rows"])
        print(arm["archive"],len(times),sum(row["choice"]["recommended"] for row in arm["rows"]),times[len(times)//2],times[int(.95*(len(times)-1))])


if __name__=="__main__":
    with compute_slot("packaged king escape recorded-input contracts"):
        qualify()
