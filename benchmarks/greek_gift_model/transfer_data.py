"""Prepare version-disjoint private actions for a Greek-specific and a field fit."""
from collections import Counter
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA,HERE,compute_slot,read,save
from benchmarks.public_policy.private_stream import export_actor

DEST=ROOT/"results/greek-gift-private-policy-transfer-input-2026-11-22-v1"
DESIGN=HERE/"adapt_policy_protocol.json"


def enroll():
    early=Counter()
    development=Counter()
    rows=[]
    for g in read(DATA/"selection.json"):
        side="white" if g["white"]=="Greek Gift" else "black"
        version=g[side+"Version"]
        if version==33:
            continue
        assert version in (25,27,28,29,30)
        other="black" if side=="white" else "white"
        team=g[other+"PlayerId"]
        (development if version==30 else early)[team]+=1
        rows.append(dict(id=g["id"],opponent=team,team=g[other],side=side,version=version))
    eligible=(t for t in early if early[t]>=100 and development[t]>=16)
    held=set(sorted(eligible,key=lambda t:sha256(t.encode()).digest())[:5])
    assert len(held)==5
    return [dict(r,held=r["opponent"] in held) for r in rows if r["version"]==30 or r["opponent"] not in held]


def sample(gid,rows):
    kept=[]
    for lo,hi,count in ((2,6,2),(7,12,4),(13,len(rows),12)):
        band=range(lo,min(hi,len(rows))+1)
        kept.extend(sorted(band,key=lambda i:sha256(f"{gid}|{i}".encode()).digest())[:count])
    return sorted(kept)


def write_rows(file,meta,rows,role):
    turns=range(1,len(rows)+1) if role=="evaluation" else sample(meta["id"],rows)
    for i in turns:
        features=rows[i-1]["features"]
        assert set(rows[i-1])=={"features","target"} and rows[i-1]["target"] in features["legal"]
        row=dict(metadata=dict(game=meta["id"],opponent=meta["opponent"],held=meta["held"],group=meta["version"],
                               side=features["side"],turn=i),**rows[i-1])
        file.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
    return len(turns)


def main():
    roster=enroll()
    archive=read(DATA/"manifest.json")
    files={r["id"]:r for r in archive["games"]}
    DEST.mkdir(parents=True,exist_ok=True)
    if (DEST/"data.json").exists():
        print("Existing complete transfer data");return
    roles=("greek","field","evaluation")
    pending={r:DEST/(r+".jsonl.part") for r in roles}
    streams={r:p.open("w") for r,p in pending.items()}
    counts=Counter()
    try:
        for meta in roster:
            f=files[meta["id"]]
            data=(ROOT/f["path"]).read_bytes()
            assert sha256(data).hexdigest()==f["sha256"]
            game=json.loads(data)
            side=meta["side"];other="black" if side=="white" else "white"
            assert game["id"]==meta["id"] and game[side]=="Greek Gift" and game[side+"Version"]==meta["version"]
            roles_here=[("evaluation",side)] if meta["version"]==30 else [("greek",side),("field",other)]
            for role,seat in roles_here:
                counts[role]+=write_rows(streams[role],meta,export_actor(game,seat),role)
    finally:
        for s in streams.values():s.close()
    hashes={}
    for role,p in pending.items():
        target=DEST/(role+".jsonl")
        p.replace(target)
        hashes[str(target.relative_to(ROOT))]=sha256(target.read_bytes()).hexdigest()
    save(DEST/"data.json",dict(roster=roster,counts=counts,sha256=hashes,sourceManifest=sha256((DATA/"manifest.json").read_bytes()).hexdigest()))
    print(dict(counts),flush=True)


if __name__=="__main__":
    if not (DATA/"manifest.json").is_file():
        with (ROOT/"data/.public-replay-collection.lock").open("r") as guard:
            print("Waiting for the verified full month",flush=True)
            fcntl.flock(guard,fcntl.LOCK_SH)
    with compute_slot("Prepare private Greek Gift and field policy examples from the completed month"):
        main()
