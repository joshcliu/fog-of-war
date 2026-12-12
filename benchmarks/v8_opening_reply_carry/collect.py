"""Fetch and independently review only this detached experiment through completion."""
import json
import subprocess
import sys
import time
from pathlib import Path

from review import DEFAULT, ROOT, report


def remote(*args):
    result=subprocess.run([sys.executable,"scripts/remote_compute.py",*args],cwd=ROOT,
                          stdout=subprocess.PIPE,text=True,check=True,timeout=600)
    return next(j for j in json.loads(result.stdout)["jobs"] if j["id"]==DEFAULT.name)


def main():
    next_fetch=0.
    while True:
        state=remote("status")
        done=state["status"] not in ("running","queued")
        if done or time.monotonic()>=next_fetch:
            state=remote("fetch","--fetch-study",DEFAULT.name)
            result=report(DEFAULT,verify=True)
            print(json.dumps(dict(status=state["status"],closed=result["closed"],arms=result["arms"],
                                  completePairs=result["matchedAssignments"],errors=len(result["errors"]))),flush=True)
            if done:
                if state["status"]!="completed" or result["closed"]!=400 or result["errors"]:
                    raise RuntimeError("Study interrupted or incomplete; inspect the archived job log.")
                official=json.loads((DEFAULT/"result.json").read_text())
                for mode,arm in result["arms"].items(): assert arm["points"]==official["arms"][mode]["points"]
                assert abs(result["pairedDifference"]-official["pointShareGain"])<1e-10
                output=ROOT/"results/local-v8-opening-reply-carry-review-2026-11-26-v3.json"
                output.write_text(json.dumps(dict(independent=result,official=official),indent=2)+"\n")
                return
            next_fetch=time.monotonic()+(360 if result["closed"] else 90)
        time.sleep(45)


if __name__=="__main__": main()
