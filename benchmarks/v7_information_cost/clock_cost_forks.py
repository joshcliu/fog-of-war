"""Play the sealed cost-saving choices with two privately informed opponents."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
from statistics import mean, median
import subprocess
import sys
import time
from types import SimpleNamespace

from benchmarks.greek_gift_model.escape_continuations import prepare_engine
from benchmarks.greek_gift_model.expert_choice_study import audit_frames, live, replay_private_prefix
from benchmarks.v7_information_cost import clock_cost as study

base=study.base
PLAN=base.read(study.HERE/"clock-cost-forks-protocol.json")
OUT=base.ROOT/"results"/PLAN["id"]
STARTER=base.ROOT/"vendor/mit-starter/baseline.py"


class Starter:
    """Begin with the starter's full sequence of private sightings, then play freely."""
    def __init__(self,side,seed,prefix,scope):
        self.process=subprocess.Popen([sys.executable,"-Bu",STARTER,"--seed",str(seed)],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        scope.callback(self.close)
        self.selector=scope.enter_context(DefaultSelector())
        self.selector.register(self.process.stdout,EVENT_READ)
        self.send(["fow",side[0]+" 180 2"])
        if self.read(15)!="ready":raise RuntimeError("capture-first startup failed")
        self.send([frame[side] for frame in prefix])

    def send(self,lines):
        self.process.stdin.write("\n".join(lines)+"\n")
        self.process.stdin.flush()

    def read(self,seconds):
        if not self.selector.select(seconds):raise TimeoutError("capture-first response deadline")
        return self.process.stdout.readline().strip()

    def move(self,views,bank):
        self.send([*views,str(bank)])
        line=self.read(bank)
        if not line.startswith("move "):raise RuntimeError("plain bot returned no move")
        return dict(move=line[5:],decisionSource="capture-first")

    def close(self):
        self.process.stdin.close()
        try:self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait()
        self.process.stdout.close()


def pair(task):
    case,rep,opponent,seed=task
    frames=study.frames_of(case);ply=case["ply"];side=case["side"];seat=int(side=="black")
    dest=OUT/"forks"/case["id"]/opponent/str(rep)
    dest.mkdir(parents=True)
    arms={};receipts=[]
    moves=[case["native"],case["choice"]]
    if (seed+int(opponent=="starter"))%2:moves.reverse()
    for move in moves:
        fork=dict(side=side,ply=ply,prefix=frames[:ply+1],postDecisionClocks=frames[ply+1]["clocks"],
                  futureSeeds=[seed],native=move,expert=next(m for m in moves if m!=move))
        with ExitStack() as scope:
            g,seats,hist=replay_private_prefix(dict(stockfish=str(base.ENGINE)),fork,study.contested.REFERENCE,24,scope)
            receipts.append(hist[-1])
            assert hist[-1]["positions"]==case["positions"] and seats[seat].context[1]==move
            if opponent=="starter":
                color=("black","white")[seat]
                assert g.pending[1-seat]==[frames[ply][color]]
                seats[1-seat]=Starter(color,seed+1000000*(1-seat),frames[:ply],scope)
            assert live.commit(g,{"move":move}) is None
            assert all(abs(a-b)<1e-5 for a,b in zip(g.clocks,fork["postDecisionClocks"],strict=True))
            result=live.play(g,seats,800)
            if not result:raise RuntimeError("Nonterminal continuation at horizon")
            live.log_game(dest,move,g,result)
            audit_frames(dict(frames=g.frames,**result),800)
            white={"0-1":0., "1-0":1., "1/2-1/2":.5}[result["result"]]
            own=g.trace[ply+2::2]
            updates=[r.get("beliefSeconds") for r in own]
            arms[move]=dict(points=1-white if seat else white,outcome=result,
                nextUpdate=updates[0] if updates else None, measuredBeliefSeconds=sum(x for x in updates if x is not None),
                measuredUpdates=sum(x is not None for x in updates), remainingOwnTurns=len(own),
                firstReply=g.frames[ply+2]["move"] if len(g.frames)>ply+2 else None,
                lastMove=g.frames[-1]["move"],sha256=base.hash_file(dest/(move+".json.gz")))
    assert receipts[0]==receipts[1]
    out=dict(id=case["id"],seed=seed,side=side,opponent=opponent,ordinary=case["native"],alternative=case["choice"],
             replay=case["hash"],historicalGroup=case["id"].rsplit("-",2)[0],arms=arms,
             gain=arms[case["choice"]]["points"]-arms[case["native"]]["points"])
    base.save(dest/"pair.json",out)
    return out


def timed(case,i,mode):
    frames=study.frames_of(case);side=case["side"];seat=int(side=="black")
    os.environ["FOGITOS_COST_CHOICE"]=mode
    args=SimpleNamespace(brain=str(study.OUT/"brain"),engine=str(base.ENGINE),seed=2695330000+i,rounds=0)
    worker=base.player.Worker(args,"candidate",side[0])
    try:
        for ply in range(seat,case["ply"]+1,2):
            last=ply==case["ply"]
            bank=frames[ply]["clocks"][seat]
            start=time.monotonic()
            end=start+bank-min(2.,bank*.25)
            forced="-" if last else frames[ply+1]["move"]
            worker.send(base.player.wire(ply//2+1,"-",forced,bank,end,[f[side] for f in frames[max(0,ply-1):ply+1]]))
            r=worker.read(end+2)
            if not r or r["seq"]!=ply//2+1 or (not last and r["choice"]!=forced):
                raise RuntimeError("Timed replay failed private transcript")
        elapsed=time.monotonic()-start
        board=live.referee.FowBoard()
        for f in frames[1:case["ply"]+1]:board.push(board.parse_uci(f["move"]))
        legal={m.uci() for m in live.referee.fow_moves(board)}
        return dict(id=case["id"],mode=mode,seed=args.seed,elapsed=elapsed,bank=bank,legal=r["choice"] in legal,
                    target=case["positions"],**{k:r.get(k) for k in (
                        "choice","ordinaryMove","positions","iterations","expansions","workAlternatives","workMinGain",
                        "workExpired","workForecastMs","searchSeconds","beliefSeconds","samplerExpired")})
    finally:
        worker.close()


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        previous=base.read(study.OUT/"result.json")
        assert previous["passed"] and previous["sealedSha256"]==base.hash_file(study.OUT/"sealed.json")
        all_cases=base.read(study.OUT/"sealed.json")["cases"]
        cases=[c for c in all_cases if c["native"]!=c["choice"]]
        assert len(cases)==4 and len(all_cases)==30 and len({c["id"].rsplit("-",2)[0] for c in cases})==3
        binary,pins=prepare_engine()
        assert base.hash_file(binary)==base.hash_file(study.contested.REFERENCE)
        assert base.hash_file(study.OUT/"brain")==base.read(study.OUT/"build.json")["binary"]
        base.save(OUT/"manifest.json",dict(roster=previous["sealedSha256"],release=pins["archive"],
            starter=base.hash_file(STARTER),candidate=base.hash_file(study.OUT/"brain"),
            protocol=base.hash_file(study.HERE/"clock-cost-forks-protocol.json"),runner=base.hash_file(Path(__file__))))
        tasks=[(case,rep,opponent,2695320000+100*i+rep)
               for rep in range(3) for opponent in ("v7","starter") for i,case in enumerate(cases)]
        with ThreadPoolExecutor(max_workers=3) as lanes:
            rows=list(lanes.map(pair,tasks))
        totals=defaultdict(lambda:[0.,0.])
        groups=defaultdict(float)
        for r in rows:
            totals[r["opponent"]][0]+=r["arms"][r["ordinary"]]["points"]
            totals[r["opponent"]][1]+=r["arms"][r["alternative"]]["points"]
            groups[r["historicalGroup"]]+=r["gain"]
        gains=[b-a for a,b in totals.values()]
        fails=sum(bool(a["outcome"]["failedSide"]) for r in rows for a in r["arms"].values())
        pts_gate=(not fails and sum(gains)>=2 and all(x>0 for x in gains) and sum(x>0 for x in groups.values())>=2)
        base.save(OUT/"terminal.json",dict(games=len(rows)*2,ordinaryThenChanged=totals,gainsBySeedGroup=groups,
                   failures=fails,passes=pts_gate, rows=rows))
        (OUT/"timed").mkdir()
        readings=[]
        for i,case in enumerate(all_cases):
            for mode in (("on","off") if i%2 else ("off","on")):
                r=timed(case,i,mode)
                base.save(OUT/"timed"/(case["id"]+"-"+mode+".json"),r)
                readings.append(r)
        active=[r for r in readings if r["mode"]=="on"]
        switched=sum(bool(r["ordinaryMove"]) and r["ordinaryMove"]!=r["choice"] for r in active)
        durations=[r["workForecastMs"] for r in active if r["workForecastMs"] is not None]
        ok=all(r["legal"] and r["positions"]==r["target"] and r["iterations"] and r["elapsed"]<r["bank"] for r in readings)
        time_gate=bool(ok and switched and len(durations)==len(active) and max(durations)<=11.)
        result=dict(forks=len(rows),games=2*len(rows),points=totals,failures=fails,groups=groups,pointsGate=pts_gate,
            timedDecisions=len(readings),timedSwitches=switched,validTimedReturns=bool(ok),
            forecastMedianMs=median(durations) if durations else None,forecastMaxMs=max(durations,default=None),
            timedGate=time_gate,advance=pts_gate and time_gate)
        base.save(OUT/"result.json",result)
        print(result,flush=True)


if __name__=="__main__":main()
