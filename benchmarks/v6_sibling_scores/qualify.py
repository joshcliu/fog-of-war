"""Measure complete UCI move maps on the frozen private-root roster."""
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_sibling_scores.build import LOCAL, SWITCH, sha

REFERENCE = ROOT/"reference/assets/stockfish14"
FORKS = ROOT/"results/sketch5-v6-paired-preference-2026-11-21-v1/pilot"


def roster():
    cases = []
    for filename in sorted(FORKS.glob("*/decision.json")):
        row = json.loads(filename.read_bytes())
        boards = sorted({fen.replace("~","") for fen, w in row["weightedSearchRoots"] if w>0})
        if len(boards)<4:
            continue
        n = min(12,len(boards))
        cases.append(dict(id=filename.parent.name, pin=sha(filename), side=row["ply"]%2,
                          boards=[boards[i*(len(boards)-1)//(n-1)] for i in range(n)]))
        if len(cases)==24:
            break
    assert len(cases)==24
    return cases


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def timeout(_sig, _frame):
    raise TimeoutError("Stockfish UCI receipt")


@contextmanager
def engine(binary,enabled):
    proc = subprocess.Popen([binary], env={**os.environ,SWITCH:str(int(enabled))},
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        def send(command):
            proc.stdin.write(command+"\n")
            proc.stdin.flush()

        def until(end):
            lines=[]
            for line in proc.stdout:
                line=line.rstrip()
                lines.append(line)
                if line.split(maxsplit=1)[0:1] == [end]:
                    return lines
            raise RuntimeError("engine exited before "+end)

        signal.alarm(20)
        send("uci")
        assert "id name Stockfish 14" in until("uciok")
        for option,value in (("Threads",1),("Hash",16)):
            send(f"setoption name {option} value {value}")
        send("ucinewgame")
        send("isready")
        until("readyok")
        signal.alarm(0)
        yield send,until
    finally:
        signal.alarm(0)
        proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def run(binary,enabled,boards,pv=256,depth=1):
    result=[]
    with engine(binary,enabled) as (send,until):
        for fen in boards:
            signal.alarm(20)
            start=time.perf_counter_ns()
            send("setoption name MultiPV value "+str(pv))
            send("position fen "+fen)
            send("go depth "+str(depth))
            lines=until("bestmove")
            elapsed=(time.perf_counter_ns()-start)/1.e9
            signal.alarm(0)
            scores={}
            nodes=0
            for line in lines[:-1]:
                tok=line.split()
                if "pv" not in tok or "score" not in tok or tok[:2]!=["info","depth"] or int(tok[2])!=depth:
                    continue
                assert "upperbound" not in tok and "lowerbound" not in tok
                i=tok.index("score")
                scores[tok[tok.index("pv")+1]]=tok[i+1]+":"+tok[i+2]
                nodes=max(nodes,int(tok[tok.index("nodes")+1]))
            move=lines[-1].split()[1]
            assert move in scores and nodes>0
            result.append(dict(fen=fen, scores=scores, best=move, nodes=nodes, seconds=elapsed))
    return result


def utility(score):
    kind,n=score.split(":")
    if kind=="mate":
        return 1. if int(n)>0 else -1.
    assert kind=="cp"
    return math.tanh(int(n)/600.)


def comparable(rows):
    return [(r["scores"], r["best"], r["nodes"]) for r in rows]


def audit(case, responses):
    ordinary, candidate=responses["off0"], responses["on0"]
    released=responses["released"]
    assert comparable(ordinary)==comparable(released)
    assert comparable(ordinary)==comparable(responses["off1"])
    assert comparable(candidate)==comparable(responses["on1"])
    regrets=[];errors=[]
    for a,b in zip(ordinary,candidate,strict=True):
        assert a["scores"].keys()==b["scores"].keys()
        values=[utility(score) for score in a["scores"].values()]
        regrets.append(max(values)-utility(a["scores"][b["best"]]))
        errors.append(statistics.mean(abs(utility(v)-utility(b["scores"][m])) for m,v in a["scores"].items()))
    def total(prefix,key):
        return statistics.mean(sum(r[key] for r in responses[prefix+str(i)]) for i in (0,1))
    return dict(id=case["id"], boards=len(regrets), regrets=regrets,
                meanLoss=statistics.mean(regrets), meanScoreError=statistics.mean(errors),
                ordinaryNodes=total("off","nodes"), candidateNodes=total("on","nodes"),
                ordinarySeconds=total("off","seconds"), candidateSeconds=total("on","seconds"))


def study():
    signal.signal(signal.SIGALRM,timeout)
    cases=roster()
    native=LOCAL/"stockfish14"
    asserts=json.loads((LOCAL/"build.json").read_bytes())
    assert sha(native)==asserts["engine"]
    assert sha(REFERENCE)==json.loads((ROOT/"reference/assets/manifest.json").read_bytes())["engineSha256"]
    dest=LOCAL/"qualification"
    dest.mkdir()
    save(dest/"roster.json",cases)
    initial="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    for depth,pv in ((1,1),(2,256)):
        a=run(native,False,[initial],pv,depth)
        b=run(native,True,[initial],pv,depth)
        assert comparable(a)==comparable(b)
    rows=[]
    for i,case in enumerate(cases):
        order=["off0","on0","on1","off1"] if i%2==0 else ["on0","off0","off1","on1"]
        r={key:run(native,key.startswith("on"),case["boards"]) for key in order}
        r["released"]=run(REFERENCE,False,case["boards"])
        save(dest/(case["id"]+".json"),r)
        rows.append(audit(case,r))
    speed=statistics.median(1-r["candidateSeconds"]/r["ordinarySeconds"] for r in rows)
    loss=statistics.mean(r["meanLoss"] for r in rows)
    regrets=[x for r in rows for x in r["regrets"]]
    within=sum(x<=.05 for x in regrets)/len(regrets)
    summary=dict(decisions=len(rows),boards=len(regrets),medianSpeedSaving=speed,meanBestMoveLoss=loss,
                 withinTolerance=within,exactlyOptimal=sum(x==0 for x in regrets),
                 meanAbsoluteError=statistics.mean(r["meanScoreError"] for r in rows),
                 nodes=[sum(r[k] for r in rows) for k in ("ordinaryNodes","candidateNodes")],
                 elapsed=[sum(r[k] for r in rows) for k in ("ordinarySeconds","candidateSeconds")],
                 passed=speed>=.20 and loss<=.025 and within>=.95,
                 scorer=sha(Path(__file__)),protocol=sha(Path(__file__).with_name("design.md")))
    save(dest/"report.json",dict(summary=summary,cases=rows))
    print(summary,flush=True)


if __name__=="__main__":
    with compute_slot("Qualify independent sibling scores on private V6 boards"):
        study()
