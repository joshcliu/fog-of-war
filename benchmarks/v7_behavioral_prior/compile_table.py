"""Compile exact opening posteriors using only focal observations and acknowledged moves."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

from benchmarks.greek_gift_model import trajectory_posterior as model

HERE = Path(__file__).resolve().parent
DESIGN = HERE/"protocol.json"
PLAN = model.read(DESIGN)
OUT = model.ROOT/"results"/PLAN["id"]


def packet(frames, side, limit):
    end = min(limit,len(frames)-2)
    views = [f[side] for f in frames[:end+1]]
    own = {i:frames[i+1]["move"] for i in range(int(side=="black"),end,2)}
    return views, own


def keys(side, views, own):
    key = side[0]
    values = {}
    for ply,view in enumerate(views):
        if ply-1 in own:
            key += "|a:"+own[ply-1]
        key += "|o:"+view
        if ply % 2 == int(side=="black"):
            values[ply]=key
    return values


def prepare():
    OUT.mkdir(exist_ok=True)
    target = OUT/"table.tsv"
    if target.exists():
        assert model.hash_file(target) == model.read(OUT/"table.json")["sha256"]
        return
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    assert model.hash_file(model.ENUM)==model.read(model.OFFERS/"cases.json")["binary"]
    policy_model = model.Prior(model.MODEL)
    @lru_cache(maxsize=8192)
    def policy(key):
        return policy_model(json.loads(key))
    tables, used, counts, files = {}, set(), Counter(), {}
    roster = [s for s in model.read(model.FIELD/"match-roster.json") if s["arm"]=="off"]
    assert len(roster)==144
    for s in sorted(roster,key=lambda s:s["id"]):
        path = model.FIELD/"match"/s["id"]/"replay.json.gz"
        files[s["id"]]=model.hash_file(path)
        side = s["color"]
        views, own = packet(model.frames_at(path),side,20)
        private = keys(side,views,own)
        queries = [f"{own.get(i-1,'-')} {views[i]} {int(i in private and private[i] not in used)}"
                   for i in range(1,len(views))]
        run = subprocess.run([model.ENUM,side],input="\n".join(queries)+"\n",text=True,capture_output=True,check=True)
        paths, sizes = defaultdict(list), {}
        for line in run.stdout.splitlines():
            tag, n, *rest = line.split()
            if tag=="size":
                sizes[int(n)]=int(rest[0])
            else:
                assert tag=="path" and len(rest)==int(n)
                paths[int(n)].append(rest)
        for i, rows in paths.items():
            assert len(rows)==sizes[i] and max(sizes[j] for j in range(1,i+1))<=4096
            hs = [x for row in rows if (x:=model.hypothetical(row,side,views,[(180.,180.)]*(i+1))) is not None]
            if len({h["placement"] for h in hs})>=2:
                tables[private[i]]=model.posterior(hs,side,policy)["model"]
                counts[f"{side}-{i}"]+=1
        used.update(private.values())
    body = "".join(f"{key}\t{board}\t{p:.17g}\n" for key,m in sorted(tables.items()) for board,p in sorted(m.items()))
    assert tables and all(abs(sum(m.values())-1.)<1e-9 for m in tables.values())
    tmp=OUT/"building-table.tsv"
    tmp.write_text(body)
    model.save(OUT/"table.json",dict(keys=len(tables),entries=sum(map(len,tables.values())),counts=counts,inputs=files,
        protocol=model.hash_file(DESIGN),source=model.hash_file(Path(__file__)),model=model.hash_file(model.MODEL),
        policy=model.hash_file(Path(model.__file__)),enumerator=model.hash_file(model.ENUM),sha256=sha256(body.encode()).hexdigest()))
    tmp.rename(target)
    print(len(tables),"private histories",sum(map(len,tables.values())),"placements",flush=True)


if __name__=="__main__":
    with model.compute_slot("Compile feasible v7 opening histories into a behavioral entry prior"):
        prepare()
