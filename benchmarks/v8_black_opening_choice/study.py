"""Matched move-two continuations conditional on a frozen Black private history."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_black_defense import study as parent

live, forks, shared = parent.live, parent.forks, parent.shared


def play_origin(plan, index, folder):
    seed = plan["origins"][index]["seed"]
    game = live.Game()
    with ExitStack() as scope:
        seats = []
        for side, color in enumerate("wb"):
            config = SimpleNamespace(brain=str(ROOT/plan["output"]/"brain"), engine=str(ROOT/plan["stockfish"]),
                                     seed=seed+1000000*side, rounds=0, role="candidate", laboratory=True, metrics=None)
            seat = live.Seat(live.CONTROL, config, color)
            scope.callback(seat.close)
            seats.append(seat)
        for ply in range(4):
            end = live.end(game)
            if end:
                return dict(index=index, status="ended before fork", outcome=end)
            decision, end = live.decide(game, seats)
            if end:
                return dict(index=index, status="ended before fork", outcome=end)
            if ply == 3:
                break
            end = live.commit(game, decision)
            if end:
                return dict(index=index, status="ended before fork", outcome=end)
        views = [frame["black"] for frame in game.frames]
        own = game.trace[1]["move"]
        if views != plan["privateViews"] or own != plan["previousOwnMove"]:
            return dict(index=index, status="other private history", privateViews=views, own=own)
        if any(s.context is None for s in seats):
            return dict(index=index, status="seat busy")
        native = decision["move"]
        order = sorted(set(plan["alternatives"]) | {native})
        random.Random(seed).shuffle(order)
        # Referee checks legality only after private-history selection has finished.
        assert set(order) <= {m.uci() for m in live.referee.fow_moves(game.board)}
        case = dict(postDecisionClocks=game.clocks.copy())
        case["postDecisionClocks"][1] += 2.
        live.log_game(folder, "prefix", game, dict(reason="matched private opening", result="*"))
        shared.save(folder/"choice.json", dict(native=native, privateViews=views, previousOwnMove=own,
                                               order=order, postDecisionClocks=case["postDecisionClocks"]))
        arms = {}
        for move in order:
            arm = forks.continuation(game,seats,case,move,seed+2000000,folder,move,False)
            arms[move] = arm
            with gzip.open(folder/(move+".json.gz")) as f:
                replay = json.load(f)
            assert replay["frames"][:4] == game.frames and replay["frames"][4]["move"] == move
            assert replay["outcome"] == arm["outcome"]
            original = arms[order[0]]
            assert arm["probes"] == original["probes"] and arm["postDecisionClocks"] == original["postDecisionClocks"]
            assert [(a["seq"],a["workers"]) for a in arm["snapshot"]] == [(a["seq"],a["workers"]) for a in original["snapshot"]]
        shared.save(folder/"arms.json", arms)
        return dict(index=index, status="forked", native=native, outcomes={k:v["outcome"] for k,v in arms.items()})


def summarize(rows, plan):
    pts = {"1-0":0., "1/2-1/2":.5, "0-1":1.}
    paired = [r for r in rows if r["status"] == "forked"]
    n = len(paired)
    failures = []
    for r in rows:
        for k,o in r.get("outcomes", {"pre":r.get("outcome",{})}).items():
            if o.get("failedSide"):
                failures.append([r["index"], k, o["failedSide"]])
    points = {m:[pts[r["outcomes"][r["native"] if m=="native" else m]["result"]] for r in paired]
              for m in ["native", *plan["alternatives"]]}
    def difference(a,b,alpha):
        ds = [x-y for x,y in zip(points[a],points[b])]
        if not ds:
            return dict(gain=None, interval=None)
        rng = random.Random(plan["bootstrapSeed"])
        boot = sorted(sum(rng.choices(ds,k=n))/n for _ in range(20000))
        tail = int(len(boot)*alpha/2)
        return dict(gain=sum(ds)/n, interval=[boot[tail],boot[-tail-1]], improved=sum(d>0 for d in ds),
                    worsened=sum(d<0 for d in ds), same=ds.count(0))
    comparisons = {m:difference(m,"native",.05/3) for m in plan["alternatives"]}
    return dict(origins=len(rows), dispositions=Counter(r["status"] for r in rows), pairedOrigins=n,
                terminalBranches=sum(len(r["outcomes"]) for r in paired), points={m:sum(xs) for m,xs in points.items()},
                nativeChoices=Counter(r["native"] for r in paired), primaryCaptureMinusE6=difference("d5c4","e7e6",.05),
                versusNativeAdjusted=comparisons, forfeits=failures, eligibleForFreshGames=[
                    m for m,r in comparisons.items() if n>=16 and not failures and r["interval"][0]>0])


def run(plan, path, out):
    assert forks.state()==1
    for name,digest in (plan["remoteHashes"]|plan["hashes"]).items():
        assert shared.sha(ROOT/name)==digest, name
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    shutil.copy2(ROOT/plan["sourceBrain"],out/"brain")
    assert shared.sha(out/"brain")==plan["remoteHashes"][plan["sourceBrain"]]
    allocation=shared.hardware(plan["resources"],len(plan["origins"]))
    lanes=shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    for stage,indices in (("qualification",[0]),("forks",range(len(plan["origins"])))):
        def worker(i,lane):
            dest=out/stage/str(i)
            dest.mkdir(parents=True,exist_ok=False)
            run=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),stage,str(i)],
                                         dest/"worker",lane,timeout=3600)
            if run["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
            return dict(ok=True,row=forks.read(dest/"receipt.json"))
        def publish(item):
            with (out/(stage+"-closed.jsonl")).open("a") as f:
                print(json.dumps(item),file=f)
        closed=shared.schedule(indices,lanes,worker,publish)
        if len(closed)!=len(indices) or any(not r["ok"] for r in closed):
            shared.save(out/"failure.json",dict(stage=stage,errors=[r for r in closed if not r["ok"]]))
            raise RuntimeError("incomplete "+stage)
        if stage=="forks":
            rows=[r["row"] for r in closed]
            assert sorted(r["index"] for r in rows)==list(indices)
            shared.save(out/"result.json",summarize(rows,plan))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    out=ROOT/plan["output"]
    if len(sys.argv)==2:
        with forks.compute_slot(plan["id"]):
            run(plan,path,out)
    else:
        stage,i=sys.argv[2],int(sys.argv[3])
        parent.configure(plan)
        dest=out/stage/str(i)
        row=parent.qualify(plan,dest) if stage=="qualification" else play_origin(plan,i,dest)
        shared.save(dest/"receipt.json",row)
