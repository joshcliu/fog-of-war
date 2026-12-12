"""A live core handback on two controlled turns. No tournament outcomes."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for, history
from benchmarks.v6_provisional_search import phase_signal as phase
from benchmarks.v6_provisional_search.linux_lease import (
    checked_reply, children_running_time, digest, physical_pair, stopped_tree
)


def give_cores(worker, cores):
    placed=set()
    for pid in {worker.proc.pid} | worker.children():
        for task in (Path("/proc")/str(pid)/"task").iterdir():
            tid=int(task.name)
            try:
                os.sched_setaffinity(tid, set(cores))
                assert os.sched_getaffinity(tid) == set(cores)
                placed.add(tid)
            except ProcessLookupError:
                continue
    assert worker.proc.pid in placed
    return len(placed)


def one_side(plan, out, side, cores):
    color="w" if side else "b"
    allowed=os.sched_getaffinity(0)
    stamp=phase.FINGERPRINT_START
    transcript=[]
    with ExitStack() as scope:
        scope.callback(os.sched_setaffinity,0,allowed)
        rx,tx=socket.socketpair(type=socket.SOCK_DGRAM)
        scope.callback(rx.close)
        scope.callback(tx.close)
        rx.settimeout(12)
        engine=(ROOT/plan["engine"]).resolve()
        primary_args=args_for(out/"brain",engine)
        primary_args.rounds=0
        os.sched_setaffinity(0,{cores[0]})
        primary=phase.PhaseWorker(primary_args,color,tx.fileno())
        scope.callback(primary.close)
        os.sched_setaffinity(0,{cores[1]})
        helper=Worker(args_for(ROOT/plan["helper"],engine),"queued-helper",color)
        scope.callback(helper.close)
        os.sched_setaffinity(0,set(cores))
        for turn,(actual,views,legal) in enumerate(history(side),1):
            if actual!="-":
                transcript.append("a:"+actual)
                stamp=phase.advance(stamp,"a",actual)
            for view in views:
                transcript.append("o:"+view)
                stamp=phase.advance(stamp,"o",view)
            end=time.monotonic()+14
            packet=wire(turn,actual,"-",25,end,views)
            if turn==1:
                primary.send(packet)
                helper.send(packet)
                boards=phase.parse_current(rx.recv(512),color,turn,stamp)
                full=primary.read(end)
                other=helper.read(end)
                assert boards and full and full["positions"]==boards and full["choice"] in legal
                assert other and other["consumed"]==transcript
                continue
            engines=helper.children()
            assert len(engines)==1 and all(Path(f"/proc/{pid}/exe").resolve()==engine for pid in engines)
            baseline=children_running_time(engines)
            helper.send(packet)
            while children_running_time(engines)-baseline<500_000:
                if time.monotonic()>=end:
                    raise RuntimeError("helper never used evaluator")
                time.sleep(.0005)
            # Induce actual overlap, then use the primary's own signal to park the helper.
            start=time.monotonic()
            primary.send(packet)
            ready=rx.recv(512)
            boards=phase.parse_current(ready,color,turn,stamp)
            assert boards and phase.parse_current(ready,color,turn-1,stamp) is None
            signal_at=time.monotonic()
            helper.pause()
            parked=stopped_tree(helper)
            helper_cpu=children_running_time(engines)-baseline
            count=give_cores(primary,cores)
            acquired=time.monotonic()
            assert helper.read(time.monotonic()+.001) is None
            full=primary.read(end)
            finished=time.monotonic()
            assert full and full["positions"]==boards and full["choice"] in legal
            assert full["iterations"]>0 and full["expansions"]>0 and finished<end
            assert parked==stopped_tree(helper)
            primary.pause()
            helper.resume()
            # This move is only observed for the test. The actual move was already chosen.
            stale=checked_reply(helper,turn,end,transcript,legal)
            return dict(side=color,turn=turn,boards=boards,primaryMove=full["choice"],
                        helperMoveAfterResume=stale["choice"],parkedTasks=len(parked),newAffinityTasks=count,
                        helperCPUBeforeParkNs=helper_cpu,
                        signalSeconds=signal_at-start,releaseSeconds=acquired-signal_at,
                        fullSeconds=finished-start,iterations=full["iterations"],expansions=full["expansions"],
                        unchangedHelperCPUWhileParked=True)
    raise RuntimeError("missing prescribed turn")


def run(path):
    plan=json.loads(path.read_bytes())
    out=ROOT/"results"/plan["id"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        shutil.copyfile(path,out/"protocol.json")
        for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
            assert digest(ROOT/name)==pin,name
        phase.build(out)
        os.environ["FOW_BOOKMARK"]="1"
        cores=physical_pair()
        cases=[one_side(plan,out,side,cores) for side in (True,False)]
        report=dict(cases=cases,cores=cores,fullGames=0,brainSHA256=digest(out/"brain"))
        with (out/"summary.json").open("x") as f:
            print(json.dumps(report,indent=2),file=f)


if __name__=="__main__":
    run(Path(sys.argv[1]))

