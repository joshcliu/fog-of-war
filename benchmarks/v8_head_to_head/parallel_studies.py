"""Run the White comparison and the qualified fork study on disjoint Sketch5 CPUs."""
import multiprocessing
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_head_to_head import study as base, white_history, preparation


def run_panel(arm, protocol, allocation):
    p=base.read(protocol)
    for f,h in (p["hashes"] | p["remoteHashes"]).items():
        if base.digest(ROOT/f)!=h:raise ValueError("pin changed: "+f)
    lanes=base.bank.shared.bounded.LANES=allocation["lanes"]
    if arm=="white":
        with patch.object(base.bank.shared,"hardware",return_value=allocation):
            white_history.run(p,protocol)
    else:
        base.save(ROOT/p["output"]/"games-allocation.json",allocation)
        preparation.full(p,protocol,lanes)


def main(protocol):
    p=base.read(protocol)
    directory=ROOT/p["output"]
    with base.bank.compute_slot(p["id"]):
        if directory.exists():raise FileExistsError(directory)
        for f,h in (p["hashes"]|p["remoteHashes"]).items():
            if base.digest(ROOT/f)!=h:raise ValueError("pin changed: "+f)
        # Admit both independently inside one compute slot. Each game worker is pinned
        # by its existing parent runner using that runner's subset of complete lanes.
        allocation=base.bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
        lanes=allocation["lanes"]
        sets=[set(lane) for lane in lanes]
        if len(lanes)<2 or len(set.union(*sets))!=sum(map(len,sets)):
            raise RuntimeError("need at least two disjoint CPU lanes")
        split=min(len(lanes)-1,max(1,round(len(lanes)*.60)))
        directory.mkdir()
        assignments={"white":lanes[:split],"preparation":lanes[split:]}
        base.save(directory/"allocation.json",dict(host=allocation,panels=assignments))
        base.save(directory/"protocol.json",p)
        pool={}
        for arm,subset in assignments.items():
            child=multiprocessing.get_context("spawn").Process(target=run_panel,
                args=(arm,ROOT/p["studies"][arm],dict(allocation,lanes=subset)),name=arm)
            child.start()
            pool[arm]=child
        for child in pool.values():child.join()
        code={arm:child.exitcode for arm,child in pool.items()}
        base.save(directory/"result.json",dict(exitCodes=code))
        if any(code.values()):raise RuntimeError(str(code))


if __name__=="__main__":main(Path(sys.argv[1]))
