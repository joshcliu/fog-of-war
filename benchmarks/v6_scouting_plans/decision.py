"""Turn a live seat's search receipt into two matched first-move choices."""
from bisect import bisect_left
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time


def sample(roots):
    parts = defaultdict(list)
    for fen, weight in roots:
        if not math.isfinite(weight) or weight < 0:
            raise ValueError("invalid root mass")
        if weight:
            parts[fen].append(weight)
    states = sorted(parts)
    if not states:
        return []
    cdf = []
    cumulative = 0.
    for fen in states:
        cumulative += math.fsum(parts[fen])
        cdf.append(cumulative)
    draws = Counter(states[bisect_left(cdf, (i + .5) * cumulative / 24)] for i in range(24))
    return sorted(draws.items())


def decide(roots, row, helper, engine, deadline):
    actions = [row["move"], row["pairAlternative"]]
    baseline = [row["pairNativeUtility"], row["pairOtherUtility"]]
    worlds = sample(roots)
    evidence = dict(moves=actions, nativeUtility=baseline, sampled=worlds,
                    shared=0, informed=0, status="no positive root mass")
    if not worlds:
        return evidence
    evidence["status"] = "expired"
    if time.monotonic() >= deadline:
        return evidence
    stream = "".join(f"{copies} {fen}\n" for fen, copies in worlds)
    with subprocess.Popen([helper, engine, *actions], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, start_new_session=True) as process:
        try:
            answer, errors = process.communicate(stream, timeout=max(0.,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            return evidence
        if process.returncode:
            raise RuntimeError(f"private planner exited {process.returncode}: {errors[-800:]}")
    table = json.loads(answer)
    evidence["table"] = table
    for mode in ("shared", "informed"):
        q = [(.5 * base + .5 * table[move][mode]) for base, move in zip(baseline,actions,strict=True)]
        evidence[mode] = int(q[1] > q[0] + .01)
    if time.monotonic() > deadline:
        return dict(evidence, shared=0, informed=0)
    return dict(evidence, status="complete")


def compile_helper(base, output):
    cpp = Path(__file__).with_name("planner.cpp")
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", "-I",base,cpp,"-o",output], check=True)
    subprocess.run([output],check=True)
