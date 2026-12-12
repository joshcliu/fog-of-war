"""Solve the initial private observation experiment exactly under specified reply laws."""
from collections import Counter, defaultdict
import ctypes
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.elite_openings import events
from benchmarks.plan_returns.filter_fit import ARCHIVE, PUBLIC
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).parent
DESIGN = HERE/"observability_design.json"
WHITE, BLACK = 0, 1


class Row(ctypes.Structure):
    _fields_ = [("move",ctypes.c_char*6), ("fen",ctypes.c_char*160), ("white",ctypes.c_char*65),
                ("black",ctypes.c_char*65), ("terminal",ctypes.c_int), ("material",ctypes.c_int)]


class Child(NamedTuple):
    move: str
    fen: str
    views: tuple
    end: int
    material: int


class Node(NamedTuple):
    fen: str
    histories: tuple
    # Probability of each seat's own past actions under its law.
    reaches: tuple


def digest(data):
    return hashlib.sha256(data).hexdigest()


def transfer(node, child, seat):
    own = b"M"+child.move.encode()+b";"
    return tuple(old+(own if i==seat else b"")+b"V"+child.views[i]
                 for i,old in enumerate(node.histories))


class OpeningTree:
    def __init__(self, binary):
        self.lib = ctypes.CDLL(str(binary))
        self.lib.opening_children.argtypes = [ctypes.c_char_p,ctypes.POINTER(Row),ctypes.c_int]
        self.checked = Counter()

    @lru_cache(maxsize=4096)
    def children(self, fen):
        buf = (Row*256)()
        n = self.lib.opening_children(fen.encode(),buf,len(buf))
        assert 0 < n <= len(buf)
        rows = {r.move.decode():Child(r.move.decode(),r.fen.decode(),(r.white,r.black),r.terminal,r.material)
                for r in buf[:n]}
        assert len(rows)==n
        if fen.endswith(" 1") or int(digest(fen.encode())[:8],16)%97==0:
            self.check(fen,rows)
        return rows

    def check(self, fen, rows):
        board=FowBoard(fen)
        legal={m.uci():m for m in fow_moves(board)}
        assert legal.keys()==rows.keys()
        for m,row in rows.items():
            board.push(legal[m])
            # At this horizon there cannot have been a third repetition or fifty quiet moves.
            end=outcome(board,Counter({position_key(board):1}))
            expected=0 if end is None else {"1-0":1,"0-1":2}[end[0]]
            material=sum((1 if p.color else -1)*[0,1,3,3,5,9,0][p.piece_type] for p in board.piece_map().values())
            assert (row.fen,row.end,row.material)==(board.fen(en_passant="fen"),expected,material), (fen,m,row)
            assert row.views==tuple(observation(board,side).encode() for side in (True,False))
            board.pop()
        self.checked["parents"]+=1
        self.checked["children"]+=len(rows)


def corpus(split):
    manifest=read(PUBLIC/"manifest.json")
    trajectory=PUBLIC/"private-trajectories.jsonl.gz"
    assert sha(ARCHIVE)==manifest["sourceManifestSha256"] and sha(trajectory)==manifest["trajectoriesSha256"]
    archive=read(ARCHIVE)
    assert archive["bothTop20"] and archive["activeVersionsOnly"]
    counts,menus=defaultdict(Counter),{}
    groups,games=set(),set()
    with gzip.open(trajectory,"rt") as stream:
        for line in stream:
            rec=json.loads(line)
            if rec["split"]!=split:continue
            groups.add(rec["group"]); games.add(rec["game"])
            for key,ply,move,legal in events(rec["prefix"],rec["events"][:5]):
                counts[key][move]+=1
                assert menus.setdefault(key,set(legal))==set(legal)
    return counts,menus,groups,games


def law(menu, weights):
    if not weights:return dict.fromkeys(menu,1/len(menu))
    assert weights.keys()<=menu.keys()
    total=sum(weights.values())
    return {m:.5/len(menu)+.5*weights.get(m,0)/total for m in menu}


def roots(tree, book, counts, menus):
    board=FowBoard()
    initial=tuple(seat+b"V"+observation(board,i==0).encode() for i,seat in enumerate((b"white",b"black")))
    nodes=[Node(board.fen(),initial,(1.,1.))]
    panels={}
    for ply in range(4):
        seat=ply%2
        next_nodes=[]
        for node in nodes:
            key=digest(node.histories[seat])
            children=tree.children(node.fen)
            if key in menus: assert menus[key]==children.keys()
            if key in book:
                panels.setdefault((ply,key),[]).append((node,node.reaches[1-seat]))
            if ply==3:continue
            probs=law(children,counts.get(key))
            for name,child in children.items():
                if child.end:continue
                reaches=list(node.reaches); reaches[seat]*=probs[name]
                next_nodes.append(Node(child.fen,transfer(node,child,seat),tuple(reaches)))
        nodes=next_nodes
    return panels


def evaluate(tree, position, action, side, counts):
    """Expected remaining layout entropy conditioned on both new views; terminal outcomes observed."""
    total=sum(w for _,w in position)
    grouped=defaultdict(Counter)
    margin=win=loss=0.
    for node,w in position:
        own=tree.children(node.fen)[action]
        mass=w/total
        if own.end:
            win+=mass*(own.end==1+side);loss+=mass*(own.end!=1+side)
            margin+=mass*own.material
            continue
        replies=tree.children(own.fen)
        key=digest(transfer(node,own,side)[1-side])
        probs=law(replies,counts.get(key))
        for reply,c in replies.items():
            p=mass*probs[reply]
            margin+=p*c.material
            if c.end:
                win+=p*(c.end==1+side);loss+=p*(c.end!=1+side)
            else:
                grouped[own.views[side],c.views[side]][c.fen.partition(" ")[0]]+=p
    live=sum(sum(dist.values()) for dist in grouped.values())
    assert abs(live+win+loss-1)<1e-8
    h=sum(p*math.log2(sumdist/p) for dist in grouped.values() for sumdist in [sum(dist.values())] for p in dist.values())
    return dict(bits=h,material=margin*(1 if side==WHITE else -1),win=win,loss=loss,views=len(grouped))


def admissible(first, second):
    return second["loss"]<=first["loss"]+1e-10 and second["win"]+1e-10>=first["win"] and second["material"]+.2500000001>=first["material"]


def design(tree,book,train,menu):
    laws=[{},train]
    panels=[roots(tree,book,c,menu) for c in laws]
    assert panels[0].keys()==panels[1].keys()
    final,ref,rows={},{},[]
    for (ply,key),position in panels[0].items():
        base=book[key]["move"]
        support=book[key]["choices"]
        moves=[m for m,r in support.items() if 4*r["support"]>=support[base]["support"]]
        assert base in moves and all(set(moves)<=tree.children(n.fen).keys() for n,_ in position)
        values={m:[evaluate(tree,panel[ply,key],m,ply%2,counts) for counts,panel in zip(laws,panels)] for m in moves}
        proposals=[]
        for m, pair in values.items():
            if m==base or not all(admissible(a,b) for a,b in zip(values[base],pair)):continue
            gain=min(a["bits"]-b["bits"] for a,b in zip(values[base],pair))
            if gain>=.1:proposals.append((-gain,-support[m]["support"],m))
        pick=min(proposals)[2] if proposals else base
        final[key]={"move":pick};ref[key]={"move":base}
        rows.append(dict(ply=ply,key=key,worldHistories=len(position),baseline=base,selected=pick,actions=values))
    return final,ref,rows


def validate(tree,book,learned,ref,counts,menus):
    panels=roots(tree,book,counts,menus)
    result={}
    for side in (WHITE,BLACK):
        rows=[]
        for (ply,key),worlds in panels.items():
            if ply%2!=side or key not in counts:continue
            a,b=ref[key]["move"],learned[key]["move"]
            before=evaluate(tree,worlds,a,side,counts)
            after=before if a==b else evaluate(tree,worlds,b,side,counts)
            rows.append(dict(key=key,ply=ply,visits=sum(counts[key].values()),base=a,action=b,before=before,after=after))
        total=sum(r["visits"] for r in rows)
        assert total
        deltas={k:sum(r["visits"]*(r["after"][k]-r["before"][k]) for r in rows)/total
                for k in ("bits","material","win","loss")}
        result[("white","black")[side]]=dict(visitedKeys=len(rows),coveredVisits=total,
                  switchedKeys=sum(r["base"]!=r["action"] for r in rows),
                  switchedVisits=sum(r["visits"] for r in rows if r["base"]!=r["action"]),delta=deltas,rows=rows)
    return result


def main():
    p=read(DESIGN); out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    binary=out/"opening-children.so"; source=HERE/"observable_children.cpp"
    subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",source,"-o",binary],check=True)
    book=read(ROOT/p["book"]);tree=OpeningTree(binary)
    train,train_menu,groups,games=corpus("train")
    learned,ref,development=design(tree,book,train,train_menu)
    save(out/"player.json",learned); save(out/"reference.json",ref);save(out/"design-positions.json",development)
    save(out/"seal.json",dict(player=sha(out/"player.json"),reference=sha(out/"reference.json"),design=sha(DESIGN),
               book=sha(ROOT/p["book"]),binary=sha(binary),source=sha(source),rules=sha(ROOT/"native/belief.cpp"),
               code=sha(Path(__file__)),training=len(games),manifest=sha(PUBLIC/"manifest.json")))
    held,private_menu,held_groups,held_games=corpus("validation")
    assert groups.isdisjoint(held_groups) and games.isdisjoint(held_games)
    result=validate(tree,book,read(out/"player.json"),read(out/"reference.json"),held,private_menu)
    save(out/"held-origins.json",result)
    summary={name:{k:v for k,v in r.items() if k!="rows"} for name,r in result.items()}
    for side,r in summary.items():
        r["possibleVisits"]=2*len(held_games)
        assert r["coveredVisits"]<=r["possibleVisits"]
    passed=all(r["switchedKeys"]>0 and r["delta"]["bits"]<=-.1 and r["delta"]["loss"]<=1e-10
               and r["delta"]["material"]>=-.25 for r in summary.values())
    audit=dict(passed=passed,heldGames=len(held_games),summary=summary,tables=len(ref),differential=tree.checked,
               trainHeldGroupsDisjoint=True,seal=sha(out/"seal.json"))
    save(out/"review.json",audit); print(json.dumps(audit))


if __name__=="__main__":
    with compute_slot("exact private opening policy and held-out reply audit"):
        main()
