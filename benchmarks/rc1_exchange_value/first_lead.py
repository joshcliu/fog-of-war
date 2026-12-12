"""Identify the first sustained material edge, including games which end with neither side obtaining it."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import gzip,json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha
ID="local-rc1-first-material-lead-2026-11-19-v1"
SIDES=("white","black")
PRICE={"p":1,"n":3,"b":3,"r":5,"q":9,"k":0,"-":0}
TRANS=str.maketrans({p:(chr(40+v)) for p,v in PRICE.items()}|{p.upper():chr(40-v) for p,v in PRICE.items() if p!="-"})

def balance(board):
    # Translate both colours to a small signed lookup; White material is positive.
    return len(board)*40-sum(board.translate(TRANS).encode("ascii"))

def load(path):
    with (gzip.open if path.suffix==".gz" else open)(path,"rt") as f:return json.load(f)

def index(square):
    return ord(square[0])-97+8*(int(square[1])-1)

def arrived(parent,frame,square):
    u=frame["move"];a=index(u[:2]);b=index(u[2:4])
    if b==square:return True
    return parent["board"][a].lower()=="k" and abs(b-a)==2 and square==(a+b)//2


def roster(p):
    archive=read(ROOT/p["public"]);ranking=read(ROOT/p["roster"])["players"]
    assert archive["bothTop20"] and archive["publicOnly"] and archive["activeVersionsOnly"]
    ranks={t["id"]:(i,t["activeVersion"]) for i,t in enumerate(ranking[:20],1)}
    groups={}
    for spec in archive["games"]:
        seats=[ranks[spec[c+"PlayerId"]] for c in SIDES]
        top=[i for i,(rank,_) in enumerate(seats) if rank<=5]
        if len(top)!=1:continue
        assert all(spec[c+"Version"]==v for c,(_,v) in zip(SIDES,seats))
        path=ROOT/spec["path"];assert sha(path)==spec["sha256"]
        frames=load(path)["frames"];opening=" ".join(f["move"] for f in frames[1:9])
        i=top[0];key=(spec["whitePlayerId"],spec["blackPlayerId"],opening)
        row=dict(game=spec["id"],side=SIDES[i],path=spec["path"],digest=spec["sha256"],panel="top5",group=opening,opponent=seats[1-i][0])
        rank=sha256((ID+spec["id"]).encode()).digest()
        if key not in groups or rank<groups[key][0]:groups[key]=(rank,row)
    rows=[v[1] for v in groups.values()]
    for panel in ("population","replication"):
        report=read(ROOT/f"results/local-rc1-historical-{panel}-review-2026-11-19.json")
        for g in report["games"]:
            if g["arm"]=="reserve":
                rows.append(dict(game=g["id"],side=g["color"],digest=g["replay"],panel=panel,group=str(g["seed"]),
                      opponent=g["opponent"],path=f"results/sketch5-rc1-historical-{panel}-2026-11-19-v1/match/{g['id']}/replay.json.gz"))
    return rows


def inspect(r):
    path=ROOT/r["path"];assert sha(path)==r["digest"];g=load(path)
    frames=g["frames"];bs=[balance(f["board"]) for f in frames]
    assert bs[0]==0
    # At a forfeit there was also no subsequent play to verify persistence at the terminal frame.
    crossing=None
    for i in range(1,len(frames)-5):
        sample=bs[i:i+5]
        sign=1 if min(sample)>=3 else -1 if max(sample)<=-3 else 0
        if not sign:continue
        mover=SIDES[(i-1)%2];other=SIDES[i%2];assert (mover=="white")==(sign==1)
        before=frames[i-1];u=frames[i]["move"];source=index(u[:2]);target=index(u[2:4]);board=before["board"]
        attacker=board[source];victim=board[target];assert before[mover][source]==attacker and before[mover][target]==victim
        ep=(attacker.lower()=="p" and u[0]!=u[2] and victim=="-")
        gain=PRICE[victim.lower()]+int(ep)+(PRICE[u[-1]]-1 if len(u)==5 else 0)
        assert (bs[i]-bs[i-1])*sign==gain and gain>0
        category=("promotion" if len(u)==5 else "enPassant" if ep else "pawn" if victim.lower()=="p" else "piece")
        crossing=dict(ply=i,leader=mover,gain=gain,advantage=bs[i]*sign,action=u,capture=category,victim=victim,
                      attacker=attacker,relative="ours" if r["side"]==mover else "theirs")
        if category=="piece" and i>=3:
            moved_victim=arrived(frames[i-2],before,target)
            moved_attacker=arrived(frames[i-3],frames[i-2],source)
            hidden=frames[i-2][other][source]=="?"
            crossing.update(victimMoved=moved_victim,attackerMoved=moved_attacker,hidden=hidden,
                            walkedIntoHidden=moved_victim and not moved_attacker and hidden)
        break
    points=.5 if g["result"]=="1/2-1/2" else float((r["side"]=="white")==(g["result"]=="1-0"))
    return dict(**r,first=crossing,points=points,reason=g["reason"])


def stats(rs):
    out={}
    for who in ("ours","theirs","neither"):
        group=[r for r in rs if (r["first"]["relative"] if r["first"] else "neither")==who]
        pieces=[r for r in group if r["first"] and r["first"]["capture"]=="piece"]
        walks=[r for r in pieces if r["first"].get("walkedIntoHidden")]
        out[who]=dict(games=len(group),points=sum(r["points"] for r in group),pieces=len(pieces),
                      hiddenWalkIns=len(walks),walkInFamilies=len({r["group"] for r in walks}))
    return out


def main():
    p=read(ROOT/"benchmarks/plans"/(ID+".json"));out=ROOT/"results"/ID;out.mkdir(exist_ok=False)
    save(out/"protocol.json",p);cases=roster(p);save(out/"roster.json",cases)
    with ProcessPoolExecutor(4) as pool:rows=list(pool.map(inspect,cases,chunksize=5))
    save(out/"games.json",rows)
    res={p:stats([r for r in rows if r["panel"]==p]) for p in ("top5","population","replication")}
    dig={}
    for domain,panels in (("public",["top5"]),("linux",["population","replication"])):
        group=[r for r in rows if r["panel"] in panels and r["first"] and r["first"]["capture"]=="piece"]
        specific=[r for r in group if r["first"].get("walkedIntoHidden")]
        dig[domain]=dict(events=len(specific),denom=len(group),families=len({r["group"] for r in specific}))
    gate=all(x["events"]>=.15*x["denom"] and x["families"]>=minimum for x,minimum in zip(dig.values(),(10,5)))
    save(out/"summary.json",dict(panels=res,tactic=dig,qualifyNeutralComparison=gate))
    print(json.dumps(dict(panels=res,tactic=dig,qualifyNeutralComparison=gate)))

if __name__=="__main__":main()
