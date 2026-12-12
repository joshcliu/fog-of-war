"""Build private policy inputs in game order, then attach teacher and referee labels."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read, save, sha
from research.joint_history_player import PrivateHistory

PLAN = ROOT/"benchmarks/plans/private-search-apprentice-2026-11-16-v1.json"
SIDES = ("white", "black")


def family(moves):
    return hashlib.sha256(" ".join(moves[:8]).encode()).hexdigest()


def select(plan):
    root = ROOT/plan["teacher"]
    manifest = read(ROOT/plan["publicManifest"])
    corpus = ROOT/plan["publicCorpus"]
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"]
    assert sha(ROOT/plan["publicManifest"]) == read(corpus/"manifest.json")["sourceManifestSha256"]
    assert sha(corpus/"private-trajectories.jsonl.gz") == read(corpus/"manifest.json")["trajectoriesSha256"]
    public = {g["id"]:g for g in manifest["games"]}
    assert read(root/"collection.json")["dataGate"]
    native = defaultdict(list)
    for spec in read(root/"protocol.json")["games"]:
        folder = root/f"game-{spec['index']:04d}"
        game = read(folder/"referee.json")
        key = family(game["moves"])
        native[spec["split"]].append(dict(group=key,path=str(folder.relative_to(ROOT)),id=folder.name,public=False,
                                           spec=spec,sourceHash=sha(folder/"referee.json"),short=len(game["moves"])<8))
    splits, excluded, reserved = {},Counter(),set()
    for split in ("test","validation","train"):
        splits[split] = [r for r in native[split] if not r["short"] and r["group"] not in reserved]
        excluded[split] = len(native[split])-len(splits[split])
        if split!="train":
            reserved.update(r["group"] for r in splits[split])
    splits["public"] = []
    with gzip.open(corpus/"private-trajectories.jsonl.gz","rt") as f:
        for line in f:
            rec=json.loads(line)
            if rec["split"]!="train" or rec["prefix"]!="white":
                continue
            if rec["group"] in reserved:
                excluded["public"]+=1
                continue
            g=public[rec["game"]]
            splits["public"].append(dict(group=rec["group"],path=g["path"],id=g["id"],public=True,sourceHash=g["sha256"]))
    sets={k:{r["group"] for r in rs} for k,rs in splits.items()}
    assert not ((sets["train"]|sets["public"]) & (sets["validation"]|sets["test"]))
    assert not sets["validation"] & sets["test"]
    return splits,excluded


def encode_game(record):
    path=ROOT/record["path"]
    is_public=record["public"]
    private, guards = {},{}
    if is_public:
        assert sha(path)==record["sourceHash"]
        game=read(path)
        moves=[r["move"] for r in game["frames"][1:]]
    else:
        assert sha(path/"referee.json")==record["sourceHash"]
        game=read(path/"referee.json");moves=game["moves"]
        receipt=read(path/"result.json")
        assert receipt["spec"]==record["spec"] and receipt["audit"]["passed"] and not receipt["censored"]
        assert (receipt["result"],receipt["reason"])==(game["result"],game["reason"])
        for side in SIDES:
            priv=path/(side+"-private.json")
            assert sha(priv)==receipt["files"][priv.name]
            private[side]=read(priv)
            rpc=path/side/"private-rpc.jsonl"
            guards[side]={}
            if rpc.is_file():
                with rpc.open() as f:
                    for line in f:
                        msg=json.loads(line)
                        v=msg["value"]
                        if msg["direction"]=="output" and v.get("row"):
                            assert v["ply"] not in guards[side]
                            guards[side][v["ply"]]=(v["move"],v["observation"],v["row"].get("kingGuard"))
    assert family(moves)==record["group"]
    frames=game["frames"]
    assert len(frames)==len(moves)+1
    b=FowBoard()
    counts=Counter({position_key(b):1})
    histories={side:PrivateHistory(side=="white") for side in SIDES}
    rows=defaultdict(list)
    for ply,uci in enumerate(moves):
        frame=frames[ply]
        for side,h in histories.items():
            text=frame[side]
            assert text==observation(b,h.white)
            if not is_public:
                assert text==private[side]["observations"][ply]
            h.observe(text)
        side=SIDES[ply%2]
        h=histories[side]
        m=chess.Move.from_uci(uci)
        legal=sorted(h.tracker.legal_moves(),key=lambda a:a.uci())
        assert m in legal and set(legal)==set(fow_moves(b)) and outcome(b,counts) is None
        detail={} if is_public else private[side]["decisions"][str(ply)]
        if detail:
            assert detail["move"]==private[side]["ownMoves"][str(ply)]==uci and detail["legal"]==[a.uci() for a in legal]
        if is_public or detail["teacher"]:
            tokens,context,actions=h.encode(legal)
            actual=targets(b,legal).astype(np.uint8)
            sampled=np.full(len(legal),-1.,dtype=np.float16)
            if not is_public and ply in guards[side]:
                reported,view,g=guards[side][ply]
                assert reported==uci and view==frame[side]
                if g and g["completed"] and set(detail["legal"])<=g["counts"].keys():
                    arr=np.array([g["counts"][a] for a in detail["legal"]],dtype=float)
                    assert np.all(arr[:,0]>=arr[:,1]) and np.all(arr>=0)
                    known=arr[:,0]>0
                    sampled[known]=arr[known,1]/arr[known,0]
            pts=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==h.white)
            rows["tokens"].append(tokens.astype(np.uint8))
            rows["context"].append(np.rint(context*64).astype(np.uint8))
            rows["actions"].append(actions.astype(np.uint8))
            rows["actual"].append(actual)
            rows["risk"].append(actual.astype(np.float16) if is_public else sampled)
            rows["label"].append(legal.index(m))
            rows["length"].append(len(legal))
            rows["ply"].append(ply)
            rows["eligible"].append(is_public or detail["targetEligible"])
            rows["value"].append(pts)
        h.record_move(m)
        b.push(m);counts[position_key(b)]+=1
    assert outcome(b,counts)==(game["result"],game["reason"])
    return {k:np.concatenate(v) if k in ("actions","risk","actual") else np.asarray(v) for k,v in rows.items()}


def main():
    p=read(PLAN);out=ROOT/p["dataOutput"]
    with compute_slot("build private search apprentice datasets"):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        splits,excluded=select(p)
        save(out/"sources.json",splits)
        stats={}
        with ProcessPoolExecutor(max_workers=6) as workers:
            for split in ("train","validation","test","public"):
                pieces=defaultdict(list)
                for index,game in enumerate(workers.map(encode_game,splits[split],chunksize=2)):
                    if not game:
                        continue
                    n=len(game["label"])
                    pieces["game"].append(np.full(n,index,dtype=np.int32))
                    for k,v in game.items():
                        pieces[k].append(v)
                d={k:np.concatenate(v) for k,v in pieces.items()}
                assert d["length"].sum()==len(d["actions"]) and len(d["tokens"])==len(d["value"])
                file=out/(split+".npz")
                np.savez_compressed(file,**d)
                stats[split]=dict(games=len(np.unique(d["game"])),families=len({s["group"] for s in splits[split]}),
                    turns=len(d["ply"]),actions=len(d["risk"]),emergency=int((~d["eligible"]).sum()),
                    seenGuardRiskActions=int((d["risk"]>=0).sum()),sha256=sha(file))
                print(split,stats[split],flush=True)
                del pieces,d
        save(out/"review.json",dict(splits=stats,excluded=excluded,planHash=sha(PLAN),sourceHash=sha(out/"sources.json"),
                    builderHash=sha(Path(__file__)),refereeHash=sha(ROOT/"vendor/mit-starter/referee.py")))


if __name__=="__main__":
    main()
