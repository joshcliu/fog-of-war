"""Exercise changes to a live tree that a fixed topology benchmark cannot detect."""
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(Path(sys.argv[1]).resolve()),str(ROOT)]
from fow_rust import EqEngine
from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks, snapshot
from benchmarks.submission_composition.study import save


def mutation():
    seed=random.Random(115700001).getstate()[1]
    engine=EqEngine(list(seed[:624]),seed[624])
    history=[]
    def turn(roots,side,weights,keys):
        engine.equilibrium_pass_reach_weighted(roots,side,weights)
        info={0:(True,keys)}
        state=[snapshot(engine,info),engine.root_node_values(roots,side),engine.root_child_values(roots,side)]
        history.append(hashlib.sha256(json.dumps(state,sort_keys=True).encode()).hexdigest())
    for reset in ('reset_tree','reset_tree_keep_infosets'):
        getattr(engine,reset)(list(seed[:624]),seed[624])
        root=engine.add_node(True,False,0.,0.,0)
        other=engine.add_node(True,False,0.,0.,0)
        a=engine.add_node(False,False,-.4,0.,1)
        b=engine.add_node(False,True,0.,1.,2)
        engine.link_children(root,[5,6],[a,b])
        engine.link_children(other,[6,5],[b,a])
        turn([root,other],True,[.2,.8],[5,6])
        turn([root,other],False,[.8,.2],[5,6])
        engine.seed_expansion(root,[.8,1.],True)
        turn([root,other],True,[.9,.1],[5,6])
        engine.link_children(other,[6,5],[a,b])
        turn([root,other],True,[.4,.6],[5,6])
        turn([other,root,root],True,[.4,.3,.3],[6,5])
        engine.reset_for_carryover(list(seed[:624]),seed[624])
        turn([other,root],False,[.7,.3],[6,5])
        engine.link_children(other,[7,9],[b,a])
        before=snapshot(engine,{0:(True,[5,6])})
        try:
            engine.equilibrium_pass_reach_weighted([root,other],True,[.5,.5])
        except ValueError:
            assert snapshot(engine,{0:(True,[5,6])})==before
        else:
            raise AssertionError("Inconsistent menu was accepted")
        engine.link_children(other,[5,6],[a,b])
        turn([root,other],True,[.2,.8],[5,6])
    return history


if __name__=='__main__':
    if sys.argv[2]=='oracle':
        basic=native_oracle_checks(115700001)
        basic['mutationSnapshots']=mutation()
        save(Path(sys.argv[4]),basic)
    else:
        from benchmarks.packed_reach.probe import measure
        save(Path(sys.argv[4]),measure(sys.argv[2],sys.argv[3]=='reverse'))
