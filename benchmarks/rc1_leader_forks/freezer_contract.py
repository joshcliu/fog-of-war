"""Exercise strict turn isolation on real parent/child process groups, including inspector interruption."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_rules_baselines import turn_isolation as original
from benchmarks.paper_clock.study import sha,save
from benchmarks.rc1_leader_forks.freezer import CheckedGroup


def inspect_case(mode):
    # The child inherits the new process group. The parent waits until it is alive
    # before presenting its pid. Both processes belong solely to this contract.
    code="import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(180)']); print(p.pid,flush=True); p.wait()"
    proc=subprocess.Popen([sys.executable,'-u','-c',code],stdout=subprocess.PIPE,start_new_session=True)
    events=[];control=CheckedGroup(proc,'white',events)
    try:
        child=int(proc.stdout.readline())
        measure=original.owned_snapshot
        def inspect(process):
            nonlocal count
            count+=1
            if (mode=='transient' and count==1) or mode=='persistent':
                raise subprocess.TimeoutExpired('ps',2)
            if mode=='integrity':raise AssertionError('fixture ownership mismatch')
            return measure(process)
        count=0
        with patch.object(original,'owned_snapshot',inspect) if mode!='normal' else nullcontext():
            try:
                control.freeze()
            except (subprocess.TimeoutExpired,AssertionError) as exc:
                assert mode in ('persistent','integrity')
                assert all(e['operation']!='freeze' for e in events)
                assert count==(2 if mode=='persistent' else 1)
                return dict(mode=mode,calls=count,error=type(exc).__name__,events=events)
        assert mode in ('normal','transient')
        snap=events[-1]['processes'];assert {p['pid'] for p in snap}=={proc.pid,child}
        assert all('T' in p['state'] for p in snap)
        time.sleep(.03)
        snap2=measure(proc)
        assert [(p['pid'],p['cpuSeconds']) for p in snap]==[(p['pid'],p['cpuSeconds']) for p in snap2]
        assert all('T' in p['state'] for p in snap2)
        control.resume()
        deadline=time.monotonic()+3
        while any('T' in p['state'] for p in measure(proc)):
            assert time.monotonic()<deadline
            time.sleep(.01)
        return dict(mode=mode,calls=count,pids=[proc.pid,child],events=events)
    finally:
        try:os.killpg(proc.pid,signal.SIGCONT);os.killpg(proc.pid,signal.SIGTERM)
        except ProcessLookupError:pass
        proc.wait(timeout=5)
        proc.stdout.close()


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_text());out=ROOT/p['output']
    for f,h in p['hashes'].items():assert sha(ROOT/f)==h
    out.mkdir(exist_ok=False);save(out/'protocol.json',p)
    with ThreadPoolExecutor(max_workers=8) as pool:
        live=list(pool.map(inspect_case,['normal']*8))
    cases=[inspect_case(mode) for mode in ('transient','persistent','integrity')]
    save(out/'contracts.json',dict(live=live,injected=cases,passed=True))

