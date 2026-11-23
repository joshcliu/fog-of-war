"""Qualify the existing process-group stop checks before the fitted-reserve game cohort."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_opening_clocks import bank_playing as bank
from benchmarks.v6_misty_transfers import isolation
from benchmarks.misty_rules_baselines import turn_isolation


class ObservedStops(isolation.PreserveStops):
    def _log_failure(self, name, started, exc):
        record=dict(operation=name, side=self.side, pid=self.proc.pid, error=repr(exc),
                    elapsed=time.monotonic()-started, at=time.monotonic())
        try:
            record["processes"]=isolation.snapshot(self.proc)
        except Exception as snapshot_error:
            record["snapshotError"]=repr(snapshot_error)
        self.events.append(dict(controlError=record))
        print(json.dumps(record),file=sys.stderr,flush=True)

    def freeze(self):
        started=time.monotonic()
        try:
            super().freeze()
        except Exception as exc:
            self._log_failure("freeze",started,exc)
            raise

    def resume(self):
        started=time.monotonic()
        try:
            super().resume()
        except Exception as exc:
            self._log_failure("resume",started,exc)
            raise


def lane_contract(dest):
    # Both descendants belong to this fixture. One must stay paused across every thaw.
    body="""import os,signal,subprocess,sys
idle=subprocess.Popen([sys.executable,'-c','import signal;signal.pause()'])
os.kill(idle.pid,signal.SIGSTOP)
os.waitpid(idle.pid,os.WUNTRACED)
active=subprocess.Popen([sys.executable,'-c','while True: pass'])
print(idle.pid,active.pid,flush=True)
sys.stdin.readline()
"""
    proc=subprocess.Popen([sys.executable,"-c",body],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          text=True,start_new_session=True)
    try:
        stopped, active=map(int,proc.stdout.readline().split())
        events=[]
        ctl=ObservedStops(proc,"fixture",events)
        cpu_start=isolation.snapshot(proc)
        with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
            for _ in range(40):
                ctl.freeze()
                a=isolation.snapshot(proc)
                time.sleep(.012)
                b=isolation.snapshot(proc)
                assert {r["pid"] for r in a}=={r["pid"] for r in b}=={proc.pid,stopped,active}
                assert all(r["state"]=="T" for r in a+b)
                assert sum(r["cpuSeconds"] for r in a)==sum(r["cpuSeconds"] for r in b)
                ctl.resume()
                time.sleep(.006)
                states={r["pid"]:r["state"] for r in isolation.snapshot(proc)}
                assert states[stopped]=="T" and states[active]!="T" and states[proc.pid]!="T"
        final=isolation.snapshot(proc)
        active_gain=next(r["cpuSeconds"] for r in final if r["pid"]==active)-next(r["cpuSeconds"] for r in cpu_start if r["pid"]==active)
        assert active_gain>0 and len(events)==80
        bank.shared.save(dest/"contract.json",dict(cycles=40, stoppedChild=stopped,activeCpuGain=active_gain))
    finally:
        try:
            os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()


def main(path):
    p=bank.read(path)
    table=bank.read(ROOT/p["calibrationResult"])
    assert table["advance"]
    if len(sys.argv)>2:
        if sys.argv[2]=="--isolation-lane":
            lane_contract(Path(sys.argv[3]))
        else:
            with patch.object(isolation,"PreserveStops",ObservedStops):
                bank.play(p,Path(sys.argv[2]),table["calibration"])
        return
    with bank.compute_slot("Qualify turn isolation, then play the fitted clock reserve with 24 lanes"):
        assert bank.state()==1
        for f,h in (p["hashes"]|p["remoteHashes"]).items():
            assert bank.shared.sha(ROOT/f)==h,f
        out=ROOT/p["output"]
        assert not out.exists()
        rehearsal=out.with_name(out.name+"-isolation")
        rehearsal.mkdir(exist_ok=False)
        alloc=bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
        lanes=bank.shared.bounded.LANES=alloc["lanes"]
        bank.shared.save(rehearsal/"allocation.json",alloc)
        def work(i):
            dest=rehearsal/str(i)
            dest.mkdir()
            result=bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,"--isolation-lane",dest],
                                                  dest/"worker",i,timeout=60)
            return result["returncode"]==0
        with ThreadPoolExecutor(max_workers=len(lanes)) as executor:
            passed=list(executor.map(work,range(len(lanes))))
        bank.shared.save(rehearsal/"result.json",dict(lanes=len(lanes), passed=passed, cyclesPerLane=40))
        if not all(passed):
            raise RuntimeError("Isolation qualification failed; no strength games launched")
        # Reuse the registered game runner, directing its pinned lane subprocesses through this observer.
        with patch.object(bank,"__file__",__file__):
            bank.run(p,path,table["calibration"])


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
