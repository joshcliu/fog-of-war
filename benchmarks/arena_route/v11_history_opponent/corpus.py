"""Prepare offline examples in a separate process without initializing CUDA."""
import collections
import concurrent.futures
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import numpy as np

HOLDOUT = {"knight vision", "duck"}
TOKENS = "-?PNBRQKpnbrqk"
CODES = {x: i for i, x in enumerate(TOKENS)}
EMPTY_HISTORY = len(TOKENS)
LUT = np.full(256, 255, dtype=np.uint8)
for token, code in CODES.items():
    LUT[ord(token)] = code


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


def stream(path):
    with gzip.open(path, "rt") as f:
        for line in f:
            yield json.loads(line)


def roster(old, future):
    rows = []
    for archive, name in [(old, "train"), (future, "future")]:
        for game in stream(archive):
            moves = game["moves"]
            if len(moves) < 8:
                continue
            day = game["createdAt"][:10]
            split = name
            if split == "future":
                split = {"2026-11-28":"val","2026-11-29":"test"}[day]
            elif day >= "2026-11-28":
                raise ValueError("Training corpus postdates temporal holdout")
            teams = {k: game["players"][k]["name"].strip().lower() for k in ("white", "black")}
            versions = {k:game["players"][k]["version"] for k in teams}
            rows.append(dict(id=game["key"], family=" ".join(moves[:8]), line=digest(" ".join(moves)),
                             day=day, teams=teams, versions=versions, split=split))
    output = {}
    seen_ids, seen_lines, later_families = set(), set(), set()
    audit = collections.Counter()
    for split in ["test", "val", "train"]:
        these_families = set()
        for r in sorted((x for x in rows if x["split"]==split), key=lambda x:x["id"]):
            reason = None
            if r["id"] in seen_ids or r["line"] in seen_lines:
                reason = "repeated_id_or_line"
            elif r["family"] in later_families:
                reason = "later_opening_family"
            elif split!="test" and set(r["teams"].values()) & HOLDOUT:
                reason = "reserved_test_team"
            if reason:
                audit[split+"/"+reason] += 1
                continue
            seen_ids.add(r["id"])
            seen_lines.add(r["line"])
            these_families.add(r["family"])
            output[r["id"]] = r
            audit[split+"/included"] += 1
        later_families.update(these_families)
    if set(x["split"] for x in output.values())!={"train","val","test"}:
        raise ValueError("Missing split")
    return output, dict(audit)


def encode_view(view, black):
    if len(view)!=64:
        raise ValueError("Malformed private observation")
    if black:
        view = "".join([view[i:i+8].swapcase() for i in range(56,-1,-8)])
    vec = LUT[np.frombuffer(view.encode("ascii"), dtype=np.uint8)]
    if (vec==255).any():
        raise ValueError("Invalid private cell")
    return vec


def move_id(text, black):
    def square(s):
        return (ord(s[0])-97 + 8*(int(s[1])-1)) ^ (56 if black else 0)
    prom = 0 if len(text)==4 else "nbrq".index(text[4])+1
    return square(text[:2]) + (square(text[2:4])<<6) + (prom<<12)


def samples(game, meta, proc, seed):
    actions, frames = game["moves"], game["frames"]
    if len(frames)!=len(actions)+1 or [f["move"] for f in frames[1:]]!=actions:
        raise ValueError("Misaligned frames in "+game["key"])
    limit = 24 if meta["split"]=="train" else 48
    selected = sorted(sorted(range(len(actions)), key=lambda i:digest(f"{seed}/{game['key']}/{i}"))[:limit])
    chosen = set(selected)
    proc.stdin.write(" ".join(("*" if i in chosen else "")+m for i,m in enumerate(actions))+"\n")
    proc.stdin.flush()
    output = []
    for i in selected:
        cols = proc.stdout.readline().split()
        black = bool(i % 2)
        mover = "black" if black else "white"
        observer = "white" if black else "black"
        if len(cols)<4 or cols[0]!=frames[i][mover] or cols[1]!=frames[i+1][observer]:
            raise ValueError(f"Frozen native/archive POV mismatch game={game['key']} ply={i}, cols={str(cols[:2])}")
        x = np.full((9,64), EMPTY_HISTORY, dtype=np.uint8)
        x[0] = encode_view(cols[0],black)
        # Only the observer's prior decision-ply views are guaranteed at inference.
        for j,k in enumerate(range(i-1,max(i-17,-1),-2)):
            x[j+1] = encode_view(frames[k][observer],black)
        ours = move_id(actions[i-1],black) if i else 32767
        codes, priors, next_matches = [], [], []
        for item in cols[3:]:
            m,p,e = item.split(":")
            codes.append(move_id(m,black)); priors.append(float(p)); next_matches.append(int(e))
        target = codes.index(move_id(actions[i],black))
        continues = i+1 < len(actions)
        if (continues and not next_matches[target]) or abs(sum(priors)-1)>1e-4 or len(set(codes))!=len(codes):
            raise ValueError(f"Frozen prior integrity: {game['key']} ply {i}")
        output.append((x, ours, codes, priors, next_matches, target, int(cols[2]), meta["teams"][mover] in HOLDOUT, i, continues))
    if proc.stdout.readline().strip()!="END":
        raise RuntimeError("Native extractor ended unexpectedly")
    return meta, output


def extract(old, future, executable, release, out, seed):
    selected, exclusions = roster(old,future)
    (out/"split.json").write_text(json.dumps({"counts":exclusions,"games":selected},sort_keys=True))
    print("locked split",exclusions,flush=True)
    local = threading.local()
    procs = []
    def start():
        p = subprocess.Popen([executable,release], text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                             env={**os.environ,"FOW_CASTLE_NO_PV":"1","FOW_EVAL_COMMAND":"evalmoves"})
        procs.append(p); local.proc = p
    def prepare(game):
        return samples(game, selected[game["key"]], local.proc, seed)
    entries = {k:[] for k in ("train","val","test")}
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3,initializer=start) as pool:
            for path,splits in [(old,{"train"}),(future,{"val","test"})]:
                pending=[]
                for game in stream(path):
                    meta=selected.get(game["key"])
                    if meta is None or meta["split"] not in splits:
                        continue
                    pending.append(pool.submit(prepare,game))
                    if len(pending)>=12:
                        for f in pending:
                            m,rows=f.result(); entries[m["split"]].append((m,rows))
                        pending=[]
                        if sum(len(v) for v in entries.values())%240==0:
                            print("extracted games",sum(len(v) for v in entries.values()),flush=True)
                for f in pending:
                    m,rows=f.result(); entries[m["split"]].append((m,rows))
    except BaseException:
        for p in procs:
            if p.poll() is None:
                p.kill()
        raise
    finally:
        for p in procs:
            p.stdin.close()
        for p in procs:
            if p.wait(timeout=10):
                raise RuntimeError("Native reader exited unsuccessfully")
    for k, data in entries.items():
        n=sum(len(rows) for _,rows in data)
        width=max(len(row[2]) for _,rows in data for row in rows)
        xs=np.empty((n,9,64),dtype=np.uint8); previous=np.empty(n,dtype=np.int32)
        moves=np.zeros((n,width),dtype=np.int32); prior=np.zeros((n,width),dtype=np.float32)
        same=np.zeros((n,width),dtype=bool); legal=np.zeros((n,width),dtype=bool)
        meta=np.zeros((n,7),dtype=np.int32)
        families={name:i for i,name in enumerate(sorted({m["family"] for m,_ in data}))}
        offset=0
        for gid,(m,rows) in enumerate(data):
            for x,ours,codes,probs,match,target,engine,held,ply,continues in rows:
                i=offset; offset+=1; size=len(codes)
                xs[i]=x; previous[i]=ours
                moves[i,:size]=codes; prior[i,:size]=probs; same[i,:size]=match; legal[i,:size]=True
                meta[i]=[target,gid,families[m["family"]],engine,int(held),ply,int(continues)]
        attempted=int((meta[:,3]!=0).sum())
        failures=int((meta[:,3]==-1).sum())
        if not attempted:
            raise RuntimeError(f"No frozen refinement attempts in {k}")
        rate=failures/attempted
        print(k,"samples",n,"refinement_attempts",attempted,"errors",failures,"skipped",n-attempted,"error rate",rate,flush=True)
        if rate>.01:
            raise RuntimeError(f"Frozen Stockfish refinement failed excessively in {k}")
        np.savez(out/(k+".npz"),x=xs,previous=previous,moves=moves,prior=prior,same=same,legal=legal,meta=meta)
        (out/(k+"-groups.json")).write_text(json.dumps({"games":[m["id"] for m,_ in data],"families":families}))
