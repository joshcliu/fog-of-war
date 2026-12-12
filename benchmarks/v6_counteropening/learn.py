"""Fit and grade one private opening intervention using full defender-history matches."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot

PANELS=ROOT/"results/local-v6-counteropening-survey-2026-11-21-v1/games.jsonl"
OUTPUT=ROOT/"results/local-v6-counteropening-2026-11-21-v1"
MATERIAL=(0,1,3,3,5,9,100)

def hashbytes(data):return hashlib.sha256(data).hexdigest()

def event(history,kind,value):
    return hashbytes((history+kind+value).encode())

def archived():
    out=[]
    for line in PANELS.read_bytes().splitlines():
        row=json.loads(line)
        folder=ROOT/row["id"]
        data=(folder/"replay.json.gz").read_bytes()
        assert hashbytes(data)==row["replay"]
        g=json.loads(gzip.decompress(data))
        s=json.loads((folder/"spec.json").read_bytes())
        out.append((row["id"]+"@"+row["seat"],s["seed"],row["seat"]=="white",g["frames"][:10]))
    return out

def prepare(games):
    replies=defaultdict(lambda:defaultdict(Counter))
    samples=defaultdict(list)
    menu_by_key={}
    for gid,seed,defender,frames in games:
        hist=["b","w"]
        board=referee.FowBoard()
        for ply,(frame,after) in enumerate(zip(frames,frames[1:])):
            for side,key in ((False,"black"),(True,"white")):
                view=frame[key]
                assert view==referee.observation(board,side)
                hist[side]=event(hist[side],"o",view)
            actual=after["move"]
            actor=board.turn
            if actor==defender:
                replies[hist[actor]][seed][actual]+=1
            elif 2<=1+ply//2<=4:
                key=hist[actor]
                menu=tuple(sorted(a.uci() for a in referee.fow_moves(board)))
                assert menu_by_key.setdefault(key,menu)==menu
                samples[key].append(dict(id=gid,seed=seed,white=actor,ply=ply,native=actual,
                    fen=board.fen(en_passant="fen",promoted=True),defenderHistory=hist[defender]))
            hist[actor]=event(hist[actor],"a",actual)
            board.push_uci(actual)
    return replies,samples,menu_by_key

@lru_cache(maxsize=200000)
def after_move(fen,uci):
    b=referee.FowBoard(fen)
    side=b.turn
    m=chess.Move.from_uci(uci)
    b.push(m)
    if b.is_attacked_by(not side,b.king(side)):return True,False,False,None,(),()
    checked=b.is_attacked_by(side,b.king(not side))
    cost=MATERIAL[b.piece_type_at(m.to_square)]
    unsafe=False
    lethal=[]
    # Capture of our piece only matters if it survives the immediate king reply.
    menu=referee.fow_moves(b)
    for reply in menu:
        takes=b.is_capture(reply) and (reply.to_square==m.to_square or
               b.is_en_passant(reply) and reply.to_square+(8 if b.turn==chess.BLACK else -8)==m.to_square)
        if not checked and not takes:continue
        price=MATERIAL[b.piece_type_at(reply.from_square)]
        b.push(reply)
        win=b.is_attacked_by(side,b.king(not side))
        if win:lethal.append(reply.uci())
        if takes and not win and (price<cost or not b.is_attacked_by(side,reply.to_square)):unsafe=True
        b.pop()
    return False,unsafe,checked,referee.observation(b,not side) if checked else None,tuple(lethal),tuple(m.uci() for m in menu) if checked else ()

def grader(table):
    @lru_cache(maxsize=100000)
    def response(history,seed):
        counts=table.get(history,{})
        families=[moves for s,moves in counts.items() if s!=seed]
        if len(families)<4:return None
        dist=Counter()
        for moves in families:
            n=moves.total()*len(families)
            dist.update({action:ct/n for action,ct in moves.items()})
        return dist

    def score(row,action):
        death,hanging,check,view,lethal,menu=after_move(row["fen"],action)
        if death:return -1.,True,hanging,False,False
        if not check:return 0.,False,hanging,False,False
        dist=response(event(row["defenderHistory"],"o",view),row["seed"])
        if dist is not None and not dist.keys()<=set(menu):
            raise ValueError("Matching private defender histories had different legal actions")
        win=sum(dist.get(a,0) for a in lethal) if dist is not None else 0.
        return win,False,hanging,True,dist is not None
    return score

def fit(rows,menu,grade):
    book={}
    for key,data in rows.items():
        groups=Counter(r["seed"] for r in data)
        if len(groups)<8:continue
        base=[grade(r,r["native"])[0] for r in data]
        scores=[]
        for a in menu[key]:
            gain=0.
            for r,b in zip(data,base):
                v,death,hanging,_,_=grade(r,a)
                if death or hanging:break
                gain+=(v-b)/groups[r["seed"]]/len(groups)
            else:
                if gain>=.12:scores.append((-gain,a))
        if scores:
            loss,a=min(scores)
            book[key]=dict(action=a,trainingGain=-loss,families=len(groups),turn=1+data[0]["ply"]//2,white=data[0]["white"])
    return book

def evaluate(book,rows,grade,games):
    first={}
    for key,records in rows.items():
        if key not in book:continue
        for r in records:
            if r["native"]==book[key]["action"]:continue
            if r["id"] not in first or r["ply"]<first[r["id"]][0]["ply"]:
                first[r["id"]]=(r,book[key]["action"])
    gains=defaultdict(list)
    changes=[]
    for gid,seed,_,_ in games:
        gain=0.
        if gid in first:
            r,choice=first[gid]
            own=grade(r,choice)
            baseline=grade(r,r["native"])
            gain=own[0]-baseline[0]
            changes.append(dict(id=gid,seed=seed,turn=1+r["ply"]//2,white=r["white"],choice=choice,native=r["native"],
                change=gain,actionGrade=own,nativeGrade=baseline))
        gains[seed].append(gain)
    values=[statistics.fmean(v) for v in gains.values()]
    avg=statistics.fmean(values)
    rng=random.Random(714023)
    bootstrap=sorted(statistics.fmean(rng.choices(values,k=len(values))) for _ in range(5000))
    ci=[bootstrap[124],bootstrap[4874]]
    families=len({r["seed"] for r in changes})
    bad=sum(any(r['actionGrade'][i] and not r['nativeGrade'][i] for i in (1,2)) for r in changes)
    return dict(games=len(games),families=len(gains),changedGames=len(changes),changedFamilies=families,
        averageImmediateGain=avg,paired95=ci,newKingOrMaterialExposure=bad,
        directThreats=sum(r["actionGrade"][3] for r in changes),supportedThreats=sum(r["actionGrade"][4] for r in changes),
        qualifies=avg>=.05 and ci[0]>0 and families>=10 and bad==0),changes

def main():
    with compute_slot("Train and grade the counterfactual private opening book"):
        OUTPUT.mkdir(exist_ok=False)
        games=archived()
        assert len({g[0] for g in games})==len(games)
        split=lambda s:int(hashbytes(str(s).encode()),16)%3==0
        training=[g for g in games if not split(g[1])]
        validation=[g for g in games if split(g[1])]
        assert not {g[1] for g in training}&{g[1] for g in validation}
        responses,positions,menus=prepare(training)
        book=fit(positions,menus,grader(responses))
        (OUTPUT/"book.json").write_text(json.dumps(book,indent=2)+"\n")
        unseen,targets,_=prepare(validation)
        report,changed=evaluate(book,targets,grader(unseen),validation)
        report.update(fittingGames=len(training),trainingFamilies=len({g[1] for g in training}),keys=len(book),
                      dataset=hashbytes(PANELS.read_bytes()),book=hashbytes((OUTPUT/"book.json").read_bytes()))
        (OUTPUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
        (OUTPUT/"changes.json").write_text(json.dumps(changed,indent=2)+"\n")
        print(json.dumps(report))

if __name__=="__main__":main()
