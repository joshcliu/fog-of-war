"""Cross-check native masks and play a complete, clocked private-history turn."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[sys.argv[1],str(ROOT)]
import fow_rust
from benchmarks.compiled_reach import wide_probe
from benchmarks.compiled_reach.frozen_frontier_build import BASE, WORK, OUT
from benchmarks.compiled_reach.frontier_dominance import restrict
from benchmarks.packed_reach.probe import setup
from benchmarks.misty_counterfactual_repair.checks import snapshot
from benchmarks.submission_composition.study import read,save,sha


def arithmetic():
    old=read(ROOT/"results/wide-refine-608-mac-v1/fixed-0-fast.json")
    fixed=wide_probe.fixed_work()
    assert fixed["oracle"]==old["oracle"] and fixed["mutations"]==old["mutations"]
    assert [g["hashes"] for g in fixed["graphs"]]==[g["hashes"] for g in old["graphs"]]
    cases=[]
    for g in fixed["graphs"]:
        t=read(ROOT/g["file"])
        changed,want=restrict(t)
        native,infos=setup(t,False)
        reference,_=setup(t,False)
        roots=t["roots"];side=t["perspective"];args=roots,side,t["weights"]
        for _ in range(128):
            native.equilibrium_pass_reach_weighted(*args)
            reference.equilibrium_pass_reach_weighted(*args)
        removed=native.freeze_frontier_dominance(roots,side)
        assert removed==want
        for i,r in changed["nodes"].items():
            keys,children=native.node_children(int(i))
            assert keys==r["keys"] and children==r["children"]
            if keys!=t["nodes"][i]["keys"]:
                reference.link_children(int(i),keys,children)
        for _ in range(480):
            native.equilibrium_pass_reach_weighted(*args)
            reference.equilibrium_pass_reach_weighted(*args)
        assert snapshot(native,infos)==snapshot(reference,infos)
        assert native.root_node_values(roots,side)==reference.root_node_values(roots,side)
        native.restore_frontier_dominance()
        assert all(native.node_children(int(i))==(r["keys"],r["children"]) for i,r in t["nodes"].items())
        cases.append(dict(graph=g["file"],edges=removed))
    return dict(defaultOffHashes=True,nativeMasks=cases,rootValuesAndRegrets=True,restored=True)


def play(case,enabled):
    base=WORK if enabled else BASE
    wide_probe.WORK=base
    src=base/"refinement/src"
    pkg=BASE/"package"
    sys.path[:0]=[str(src),str(pkg),str(pkg/"vendor/mit-starter")]
    import fow_bounded
    fow_bounded.ENABLE_FRONTIER_DOMINANCE=enabled
    exit_method=fow_bounded.Turn.__exit__
    stat={}
    def inspect_turn(turn,*args):
        stat["removedEdges"]=getattr(turn,"frontier_removed",None)
        return exit_method(turn,*args)
    fow_bounded.Turn.__exit__=inspect_turn
    result=wide_probe.decision(case,"fastRefine128")
    result.update(stat)
    return result


if __name__=="__main__":
    task=sys.argv[2]
    lib,=Path(fow_rust.__file__).parent.glob("*.so")
    assert lib.parent.parent.resolve()==Path(sys.argv[1]).resolve()
    report=arithmetic() if task=="contracts" else play(Path(sys.argv[4]),task=="on")
    save(Path(sys.argv[3]),dict(native=sha(lib),**report))
