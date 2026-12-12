"""Same authentic private history with fixed, staged, or growing anytime search."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save


def decision(plan,arm,case):
    source=ROOT/plan['work']/'source/src'
    sys.path.insert(0,str(source))
    import fow_bounded as b
    b.ENABLE_STAGED_EXPANSION=arm in ('staged','growth')
    b.ENABLE_ANYTIME_GROWTH=arm=='growth'
    from benchmarks.compiled_reach.deadline_probe import decision as base
    exit_turn=b.Turn.__exit__
    extra=[]
    def capture(turn,*args):
        extra.append(dict(atomicExpansions=getattr(turn,'atomic_expansions',0),
            atomicMaxSeconds=getattr(turn,'atomic_expansion_max_seconds',0.),
            decisionRefreshes=getattr(turn,'decision_refreshes',0),
            capacity=b.search_node_ceiling(),growthFrozen=getattr(turn,'growth_frozen',False)))
        return exit_turn(turn,*args)
    b.Turn.__exit__=capture
    result=base(plan,'off' if arm=='off' else 'deadline',case)
    result['arm']=arm
    result['growth']=extra[-1]
    return result


if __name__=='__main__':
    plan,arm,case,out=sys.argv[1:]
    save(Path(out),decision(read(Path(plan)),arm,Path(case)))
