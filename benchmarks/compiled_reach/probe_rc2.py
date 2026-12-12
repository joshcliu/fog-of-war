"""Check actual package exception routing as well as native game arithmetic."""
from pathlib import Path
from types import SimpleNamespace
import runpy
import sys
import random

ROOT=Path(__file__).resolve().parents[2]
native=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(native),str(ROOT)]
from fow_rust import EqEngine
from benchmarks.compiled_reach.probe import mutation
from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks
from benchmarks.submission_composition.study import save


def routing():
    repair=runpy.run_path(str(native.parent.parent/'benchmarks/misty_fog_rules/repair.py'))['discard_invalid_search']
    state=random.Random(116000001).getstate()[1]
    results=[]
    for wrong_owner in (False,True):
        engine=EqEngine(list(state[:624]),state[624])
        roots=[engine.add_node(True,False,0.,0.,17),engine.add_node(not wrong_owner,False,0.,0.,17)]
        leaf=engine.add_node(False,True,0.,1.,18)
        other=engine.add_node(False,True,0.,-1.,19)
        engine.link_children(roots[0],[4,8],[leaf,other])
        engine.link_children(roots[1],[8,4] if wrong_owner else [8,5],[leaf,other])
        subject=SimpleNamespace(private_history='preserved',_eq_engine=engine)
        try:
            engine.equilibrium_pass_reach_weighted(roots,True,[.5,.5])
        except ValueError as error:
            assert str(error)=='inconsistent owner/actions in information set 17'
            repair(subject,error)
            assert subject._eq_engine is None and subject.private_history=='preserved'
            results.append(str(error))
        else:
            raise AssertionError('Expected inconsistent information set')
    unrelated=ValueError('unrelated error')
    try:
        repair(subject,unrelated)
    except ValueError as error:
        assert error is unrelated
    else:
        raise AssertionError('Unexpected error swallowed')
    return results


if sys.argv[2]=='oracle':
    results=native_oracle_checks(116000001)
    results['mutationSnapshots']=mutation()
    results['routed']=routing()
    save(Path(sys.argv[4]),results)
else:
    from benchmarks.packed_reach.probe import measure
    save(Path(sys.argv[4]),measure(sys.argv[2],sys.argv[3]=='reverse'))
