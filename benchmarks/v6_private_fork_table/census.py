"""Find aliased V6 private decisions with genuine natural continuations on different boards."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_counteropening.grade_routes import load_roster
from benchmarks.v6_unseen_attack.study import roster, replay

OUT=ROOT/"results/local-v6-private-fork-table-2026-11-21-v1"

def save(path,data):
    with (OUT/path).open("x") as f:
        json.dump(data,f,indent=2,sort_keys=True)
        f.write("\n")

def digest(events):
    return hashlib.sha256(json.dumps(events,separators=(",",":")).encode()).hexdigest()

def turns(folder,color,seed):
    g=replay(folder); board=referee.FowBoard()
    private={c:[c] for c in ("white","black")}; moves=[]
    for ply,(f,n) in enumerate(zip(g["frames"][:12],g["frames"][1:13])):
        for c in private:
            assert referee.observation(board,c=="white")==f[c]
            private[c].append(f[c])
        side="white" if board.turn else "black"
        m=n["move"]
        if side==color and 4<=ply<12:
            menu=sorted(a.uci() for a in referee.fow_moves(board))
            other="black" if side=="white" else "white"
            yield dict(key=digest(private[side]+[menu]),color=color,game=folder,seed=seed,ply=ply,
                       position=board.fen(en_passant="fen",promoted=True),opponentHistory=digest(private[other]),
                       events=list(private[side]),menu=menu,action=m,opening=moves[:6])
        private[side].append(m);moves.append(m);board.push_uci(m)

def fit(games):
    groups=defaultdict(list)
    for name,c,seed in games:
        for r in turns(name,c,seed):groups[r["key"]].append(r)
    table={}
    for key,entries in groups.items():
        first=entries[0]
        assert all(r["events"]==first["events"] and r["menu"]==first["menu"] for r in entries)
        families={r["seed"] for r in entries};fens={r["position"] for r in entries}
        counts=Counter(a for a,s in {(r["action"],r["seed"]) for r in entries})
        actions=sorted((a for a in counts if counts[a]>=2),key=lambda a:(-counts[a],a))
        if len(families)>=6 and len(fens)>=3 and len(actions)>=2:
            table[key]=dict(events=first["events"],menu=first["menu"],ply=first["ply"],side=first["color"],
                            actions=actions[:2],actionFamilies=counts,positions=sorted(fens),families=len(families),
                            origins=[{k:r[k] for k in ("game","ply","seed","position","opponentHistory","action","opening")} for r in entries])
    return table,len(groups)

def run():
    with compute_slot("Measure full-private-history opportunities for paired V6 continuations"):
        OUT.mkdir(exist_ok=False)
        hist=[(g.name,g.defender,g.seed) for g in load_roster(False)]
        table,raw=fit(hist)
        save("table.json",table)
        heldout=roster()["heldout"]
        assert len(heldout)==50 and {r[2] for r in hist}.isdisjoint(r[2] for r in heldout)
        matches=[]
        for game,c,seed in heldout:
            for r in turns(game,c,seed):
                if r["key"] not in table:continue
                t=table[r["key"]]
                assert r["events"]==t["events"] and r["menu"]==t["menu"]
                openings={tuple(o["opening"]) for o in t["origins"]}
                matches.append(dict(game=game,color=c,ply=r["ply"],key=r["key"],seed=seed,action=r["action"],
                                    coveredAction=r["action"] in t["actions"],newFen=r["position"] not in t["positions"],
                                    sixPlyOverlap=(tuple(r["opening"]) in openings) if len(r["opening"])==6 else None))
                break
        report=dict(trainingSeats=len(hist),privateKeys=raw,qualifiedKeys=len(table),heldoutSeats=len(heldout),
                    matchedSeats=len(matches),matchedFamilies=len({r["seed"] for r in matches}),
                    matchedAtPly=Counter(r["ply"] for r in matches),novelFen=sum(r["newFen"] for r in matches),
                    nominatedActionPlayed=sum(r["coveredAction"] for r in matches),
                    sixPlyOverlap=sum(r["sixPlyOverlap"] is True for r in matches),
                    sixPlyAvailable=sum(r["sixPlyOverlap"] is not None for r in matches))
        report["gate"]=len(matches)>=20 and report["novelFen"]>=8
        report["tableHash"]=hashlib.sha256((OUT/"table.json").read_bytes()).hexdigest()
        save("matches.json",matches);save("summary.json",report)
        print(json.dumps(report))

if __name__=="__main__":run()

