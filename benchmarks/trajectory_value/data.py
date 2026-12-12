"""Build strictly grouped outcome and private-counterfactual supervision from native search games."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.leaf_learning.fit import FowBoard,StockfishLeafEval,WorldValue,chess,digest,read
from benchmarks.contextual_search.advantage_study import sources,private_record
from referee import fow_moves,observation

ODD=429
DIM=435
SF=44


def hash_text(text):
    return sha256(text.encode()).hexdigest()


def catalog(plan):
    records=[]
    parents={}
    def representative(x):
        parents.setdefault(x,x)
        if parents[x]!=x:
            parents[x]=representative(parents[x])
        return parents[x]
    for name in plan["studies"]:
        folder=ROOT/"results"/name
        p=read(folder/"protocol.json")
        assert read(folder/"review.json") and (folder/"pins.json").exists()
        jobs=defaultdict(list)
        for j in p["jobs"]: jobs[j["parent"]].append(j)
        for c in p["cases"].values():
            origin=ROOT/p["discovery"]/c["id"]
            prefix=[e["move"] for e in read(origin/"prefix.json")]
            assert len(prefix)==c["ply"] and len(prefix)>=8
            op="o/"+hash_text(" ".join(prefix[:8]))
            seed="s/"+str(c["originSeed"])
            a,b=representative(seed),representative(op)
            parents[max(a,b)]=min(a,b)
            records.append(dict(name=name,folder=folder,case=c,protocol=p,origin=origin,
                                prefix=prefix,opening=op,seed=seed,jobs=jobs[c["index"]]))
    for r in records:
        r["group"]=representative(r["opening"])
        r["split"]="test" if int(hash_text("trajectory-value-v1/"+r["group"]),16)%4==0 else "train"
    for key in ("opening","seed","group"):
        sets=[{r[key] for r in records if r["split"]==s} for s in ("train","test")]
        assert sets[0].isdisjoint(sets[1])
    return records


class Encoder:
    def __init__(self,plan):
        self.engine=StockfishLeafEval(path=ROOT/plan["engine"])
        self.model=WorldValue(ROOT/plan["parentLibrary"])

    @lru_cache(maxsize=8192)
    def scores(self,fen):
        b=chess.Board(fen)
        if not b.is_valid(): return {}
        return self.engine.evaluate_children(b,True)

    def after(self,b,move,raw):
        b.push(move)
        try:
            features=np.zeros(DIM,dtype=np.float32)
            features[:44]=self.model.features(b)
            features[SF]=raw
            for kind in chess.PIECE_TYPES:
                for color in (True,False):
                    pieces=b.pieces(kind,color)
                    for sq in pieces:
                        orient=sq if color else chess.square_mirror(sq)
                        features[45+64*(kind-1)+orient]+=1. if color else -1.
                    features[ODD+kind-1]+=len(pieces)/(16. if kind==1 else 4.)
            return features
        finally:
            b.pop()


def native_trace(r):
    c=r["case"]
    if "family" in c and "variant" in c:
        selection=read(r["origin"].parent/"selection.json")[c["family"]]
        index=selection["branches"][c["variant"]]
        directory=ROOT/"results"/selection["study"]/f"branch-{index:04d}"/c["side"]
        packet=private_record(directory,c["ply"])
        return packet["row"], directory/"private-rpc.jsonl"
    return sources(r["name"],c,r["origin"])


def menu_data(r,enc):
    c=r["case"]
    record,trace=native_trace(r)
    if not record or record.get("error") or not record.get("roots"):return None,"no private search roots",None
    private=read(r["origin"]/(c["side"]+"-private.json"))
    view=private["observations"][-1]
    side=c["side"]=="white"
    roots=record["roots"]
    count=min(8,len(roots))
    fens=[roots[(2*i+1)*len(roots)//(2*count)] for i in range(count)]
    target_menu=None
    array=[]
    for fen in fens:
        fog=FowBoard(fen)
        options={m.uci() for m in fow_moves(fog)}
        if fog.turn!=side or observation(fog,side)!=view or (target_menu is not None and target_menu!=options):
            return None,"root failed private observation or menu",None
        target_menu=options
        assert set(c["actions"])<=options
        raw=enc.scores(fen)
        moves=[chess.Move.from_uci(a) for a in c["actions"]]
        if not all(m in raw for m in moves):return None,"ordinary evaluator missing a candidate in a private world",None
        board=chess.Board(fen)
        array.append([enc.after(board,m,raw[m]) for m in moves])
    return np.array(array),"included",dict(path=str(trace.relative_to(ROOT)),sha256=digest(trace),sampledWorlds=count)


def collect(plan):
    records=catalog(plan)
    x=[];y=[];game=[];groups=[];split=[];surveys=[];skips=Counter();games=[];seen=set();panels=[]
    enc=Encoder(plan)
    try:
        for r in records:
            c=r["case"];side=c["side"]=="white";key=r["name"]+"/"+c["id"]
            board=FowBoard()
            for a in r["prefix"]:board.push_uci(a)
            menu,reason,source=menu_data(r,enc)
            skips[reason]+=1
            bycell=defaultdict(dict)
            for j in r["jobs"]:
                folder=r["folder"]/f"branch-{j['index']:04d}"
                result=read(folder/"result.json")
                assert result["status"]=="complete" and result["job"]==j
                reward={"1-0":1.,"0-1":-1.,"1/2-1/2":0.}[result["result"]]
                events=[json.loads(line) for line in (folder/"moves.jsonl").read_text().splitlines()]
                assert len(events)==result["plies"] and events[0]["move"]==c["actions"][j["action"]]
                assert events[0]["source"]=="forced" and all(e["source"] in ("search","search_checkpoint","emergency") for e in events[1:])
                cell=bycell[(j["opponent"],j["repeat"],j["seed"])]
                assert j["action"] not in cell
                cell[j["action"]]=(1.+reward*(1 if side else -1))/2.
                token=hash_text(" ".join(r["prefix"]+[e["move"] for e in events]))
                if token in seen:
                    skips["duplicate trajectory"]+=1
                    continue
                seen.add(token)
                b=board.copy(stack=False)
                samples=0
                offset=int(token[:8],16)%8
                idx=len(games)
                for step,e in enumerate(events):
                    move=b.parse_uci(e["move"])
                    if step%8==offset:
                        raw=enc.scores(b.fen(en_passant="fen"))
                        if move in raw:
                            x.append(enc.after(b,move,raw[move]))
                            y.append(reward);game.append(idx);groups.append(r["group"]);split.append(r["split"])
                            samples+=1
                    b.push(move)
                games.append(dict(id=idx,study=r["name"],case=c["id"],branch=j["index"],group=r["group"],
                                  split=r["split"],samples=samples,terminal=reward,pathHash=token))
            assert all(set(v)==set(range(len(c["actions"]))) for v in bycell.values())
            defenders=sorted({d for d,_,_ in bycell})
            assert defenders==["misty-resolve","release"]
            points=np.array([[np.mean([vals[i] for k,vals in bycell.items() if k[0]==d])
                              for i in range(len(c["actions"]))] for d in defenders])
            if menu is not None:
                surveys.append(dict(key=key,group=r["group"],split=r["split"],side=side,
                                    features=menu,points=points,actions=c["actions"],defenders=defenders))
            panels.append(dict(key=key,group=r["group"],split=r["split"],reason=reason,source=source,
                               cells=len(bycell),offered=c["actions"],opening=r["opening"],originSeed=c["originSeed"]))
    finally:
        enc.engine.close()
        enc.scores.cache_clear()
    return dict(x=np.array(x),y=np.array(y,dtype=np.float32),game=np.array(game),group=np.array(groups),
                split=np.array(split)),surveys,dict(games=games,panels=panels,counts=dict(skips))
