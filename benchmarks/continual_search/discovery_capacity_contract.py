"""Native parity, atomic-capacity refusal and controller publication regression."""
import json


def contracts(plan, output):
    from referee import FowBoard, fow_moves, observation
    from fow_chess.rules import ChessRules
    from fow_chess.engine_profile import PROFILES
    from research.continual_search.discovery_reporting import Session as Original
    from research.continual_search.discovery_capacity import Session, DiscoveryCapacityExceeded
    from benchmarks.continual_search.native_probe_v7 import fingerprint
    from benchmarks.continual_search.controller_discovery_capacity import Controller
    PROFILES['v1.6'].apply_process_flags(); rules=ChessRules()
    class Material:
        def evaluate(self,b,s):return rules.material_leaf_eval(b,s)
        def evaluate_children(self,b,s):return {}
    safe=FowBoard('k6r/8/8/8/8/8/3N4/3K4 w - - 0 1')
    threat=FowBoard('k2r4/8/8/8/8/8/3N4/3K4 w - - 0 1')
    legal=list(fow_moves(safe));view=observation(safe,True);results=[]
    for cls in (Original,Session):
        s=cls(True,plan['contractSeed'],continual=False,balanced_exploration=True)
        s.solve([safe.fen()],view,None,legal,Material(),rules,iterations=32)
        if cls is Session:
            old=s.state;old_limit=s.node_limit;before=fingerprint(old.engine,old.roots,True)
            s.node_limit=old.engine.memory_stats()['n_nodes']+len(legal)
            try:s.reconsider([threat.fen()],view,legal,Material(),rules,iterations=64)
            except DiscoveryCapacityExceeded:pass
            else:raise AssertionError('Incomplete root allocation accepted')
            assert s.state is old and fingerprint(old.engine,old.roots,True)==before
            s.node_limit=old_limit
        m,r=s.reconsider([threat.fen()],view,legal,Material(),rules,iterations=64)
        results.append((m.uci(),r['policy'],r['value'],fingerprint(s.state.engine,s.state.roots,True)))
    assert results[0]==results[1], 'Capacity precheck changed a successful search or RNG'
    c=Controller(True,plan['contractSeed']+1,directed=True)
    try:
        def refuse(*args,**kwargs):raise DiscoveryCapacityExceeded('Injected at refinement entry')
        c.session.reconsider=refuse
        move,row=c.play([observation(FowBoard(),True)],180.,2.)
        assert row['source']=='discovery-initial' and not row['refinedSearch']
        assert row['discovery']['refinementCapacityExceeded']
        assert move.uci()==row['initialSearch']['publishedAnalysis']['selected']
        assert row['search']==row['initialSearch'] and row['seconds']<=5.15
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        with output.open('x') as f:json.dump(row,f,indent=2)
    finally:c.close()
    return dict(passed=True,successfulPathNativeParity=True,atomicCapacityRefusal=True,
                completedInitialPolicyPreserved=True,controllerRemainsWithinBudget=True)
