"""Compare forcing attacks on simulated private worlds with the independent referee on original games."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import ctypes
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
from time import monotonic
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.early_trap.study import forced_now

class AttackOracle:
    def __init__(self,lib):
        self.lib=ctypes.CDLL(str(lib))
        self.run=self.lib.attack_moves
        self.run.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_size_t)
        self.run.restype=ctypes.c_int
        self.buffer=ctypes.create_string_buffer(4096)

    def get(self,fen):
        if self.run(fen.encode(),self.buffer,len(self.buffer)):
            raise ValueError("Unable to evaluate private FEN")
        return {s[:-1]:s[-1] for s in self.buffer.value.decode().splitlines()}


def analyze(row,oracle):
    native=row["move"]
    g=row.get("kingGuard") or {}
    roots=list(dict.fromkeys(row.get("roots") or []))
    snap=row.get("snapshot") or {}
    exact=snap.get("coverage")=="exact" and snap.get("size")==len(roots)
    if (row["source"] not in ("search","search_checkpoint") or row.get("error") or not roots
            or not g.get("completed") or (g["endpoint"],g["digest"])!=(row["ply"],row["digest"])
            or row["inputClockSeconds"]<15 or (len(roots)<8 and not exact)):
        return None
    menu=set(g["counts"])
    n=g["worlds"]
    if not n or g["counts"].get(native,(0,0))[0]!=n:return None
    wins=Counter()
    for fen in roots:
        estimate=oracle.get(fen)
        if set(estimate)!=menu:return dict(status="root menu mismatch")
        wins.update(m for m in menu if estimate[m]=="W")
    values=g.get("values") or {}
    eligible=[m for m in menu if m!=native and g["counts"][m][0]==n and g["counts"][m][1]<=g["counts"][native][1]
              and wins[m]>=wins[native]+max(1 if exact else 2,(len(roots)+7)//8)]
    selected=min(eligible,key=lambda m:(-wins[m],g["counts"][m][1],-values.get(m,-1000),m),default=native)
    return dict(status="scored",choice=selected,native=native,worlds=len(roots),exact=exact,ply=row["ply"],
                nativeWins=wins[native],chosenWins=wins[selected],guardLosses=[g["counts"][a][1] for a in (native,selected)],guardWorlds=n)


def scan(args):
    game,lib=args
    oracle=AttackOracle(lib)
    first=None; statuses=Counter();timings=[]
    for line in (ROOT/game["folder"]/"opponent.jsonl").open():
        row=json.loads(line)
        start=monotonic()
        result=analyze(row,oracle)
        elapsed=monotonic()-start
        statuses[(result or {}).get("status","unavailable")]+=1
        if not result or result["status"]!="scored":continue
        timings.append(elapsed)
        if result["choice"]!=row["move"] and first is None:first=dict(**result,seconds=elapsed)
    return dict(game=game,first=first,counts=dict(statuses),timings=timings)


def label(board,move,reps):
    side=board.turn
    board.push_uci(move)
    k=position_key(board);reps[k]+=1
    terminal=outcome(board,reps)
    if terminal:
        status="W" if terminal[0]==("1-0" if side else "0-1") else ("-" if terminal[0]=="1/2-1/2" else "L")
    else:
        status="W" if forced_now(board,reps) else "-"
    reps[k]-=1;board.pop()
    return status


def main(path):
    p=read(path)
    with compute_slot("independent private forcing-attack survey on frozen opponent seats"):
        base=ROOT/p["output"]
        base.mkdir(exist_ok=False)
        save(base/"design.json",p)
        for k,v in p["pins"].items():assert sha(ROOT/k)==v,k
        lib=base/"forcing.so"
        subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC","benchmarks/early_trap/forcing_attack.cpp","-o",str(lib)],check=True)
        games=read(ROOT/p["games"])["games"]
        with ProcessPoolExecutor(3) as pool:
            reports=list(pool.map(scan,[(g,lib) for g in games]))
        times=sorted(t for r in reports for t in r.pop("timings"))
        save(base/"private-offers.json",reports)
        oracle=AttackOracle(lib)
        aggregate=Counter(); examples=[]; opportunity=[]; allstats=Counter()
        for r in reports:
            g=r["game"]; b=FowBoard(); reps=Counter({position_key(b):1}); side=g["side"]=="white"
            replay=read(ROOT/g["folder"]/"replay.json");first=r["first"];factualCount=0
            for ply,frame in enumerate(replay["frames"][1:]):
                move=frame["move"]
                if b.turn==side:
                    aggregate["ownMoves"]+=1
                    fast=oracle.get(b.fen(promoted=True,en_passant="fen"))
                    attacks=[a for a,v in fast.items() if v=="W" and label(b,a,reps)=="W"]
                    if attacks:
                        factualCount+=1
                        aggregate["winningPositions"]+=1;aggregate["nativeFound"]+=move in attacks
                        opportunity.append(dict(game=g["folder"],ply=ply,native=move,attacks=attacks))
                    if first and first["ply"]==ply:
                        assert move==first["native"]
                        outcomes=[label(b,a,reps) for a in (move,first["choice"])]
                        assert (first["choice"] in attacks)==(outcomes[1]=="W")
                        aggregate["offers"]+=1
                        aggregate["newWin"]+=int(outcomes[1]=="W" and outcomes[0]!="W")
                        aggregate["discardedWin"]+=int(outcomes[0]=="W" and outcomes[1]!="W")
                        aggregate["newLoss"]+=int(outcomes[1]=="L" and outcomes[0]!="L")
                        aggregate["removedLoss"]+=int(outcomes[0]=="L" and outcomes[1]!="L")
                        examples.append(dict(offer=first,game=g,truth=outcomes))
                b.push_uci(move);reps[position_key(b)]+=1
            aggregate["games"]+=1
            aggregate["gamesWithWinAvailable"]+=factualCount>0
            allstats.update(r["counts"])
        save(base/"actual-opportunities.json",opportunity)
        save(base/"offer-outcomes.json",examples)
        byhalf={}
        for group in ("A","B"):
            selections=[e for e in examples if ("AB"[int(hashlib.sha256(str(e["game"]["seed"]).encode()).hexdigest(),16)%2])==group]
            byhalf[group]=dict(families=len({e["game"]["seed"] for e in selections}),offers=len(selections),
                newWin=sum(e["truth"][1]=="W" and e["truth"][0]!="W" for e in selections),
                discardedWin=sum(e["truth"][0]=="W" and e["truth"][1]!="W" for e in selections),
                newLoss=sum(e["truth"][1]=="L" and e["truth"][0]!="L" for e in selections),
                removedLoss=sum(e["truth"][0]=="L" and e["truth"][1]!="L" for e in selections))
        passed=all(v["families"]>=4 and v["newWin"]>v["discardedWin"] and v["newLoss"]<=v["removedLoss"] for v in byhalf.values())
        result=dict(counts=dict(aggregate),availability=dict(allstats),bySeedFamily=byhalf,passed=passed,
                    seconds=dict(median=statistics.median(times),p99=times[int(.99*len(times))],max=max(times)),binary=sha(lib))
        save(base/"summary.json",result);print(result)

if __name__=="__main__":
    main(Path(sys.argv[1]))
