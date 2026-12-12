"""Native persistence through authentic private transitions; no playing policy."""
import hashlib
import json
import os
from pathlib import Path
import random
import time
from unittest.mock import patch

from benchmarks.misty_partial_refinement.analysis import snapshot, analyse
from benchmarks.misty_partial_refinement.probe import native_check
from research.continual_search.forest import Forest
from research.continual_search.conditioning_v6 import condition
from research.continual_search import knowledge

ROOT=Path(__file__).resolve().parents[2]


def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(x,f,indent=2);f.write('\n')


def rng(seed):
    state=random.Random(seed).getstate()[1]
    return list(state[:624]),state[624]


def fingerprint(engine,roots,side):
    tree=snapshot(engine,roots,[1/len(roots)]*len(roots),side)
    state={}
    for n in tree['nodes'].values():
        i=n['info']
        state[i]={k:[engine.regret_get(i,k),engine.last_regret_get(i,k),
            engine.visit_count_get(i,k),engine.value_sum_get(i,k),
            engine.value_sq_sum_get(i,k),engine.last_strategy_get(i,k)] for k in n['keys']}
    return hashlib.sha256(json.dumps([tree,state],sort_keys=True).encode()).hexdigest()


def audit_fork(engine, roots, side, seed):
    before=fingerprint(engine,roots,side)
    copied,pairs,policies=engine.fork_continual(roots,*rng(seed))
    mapping=dict(pairs);new_roots=[mapping[r] for r in roots]
    blueprint={i:dict(zip(keys,probs,strict=True)) for i,keys,probs in policies}
    infos={}; reverse={}
    for old,new in pairs:
        oi=engine.node_infoset(old);ni=copied.node_infoset(new)
        assert infos.setdefault(oi,ni)==ni and reverse.setdefault(ni,oi)==oi
        assert copied.node_fen(new)==engine.node_fen(old)
        assert copied.continual_history(new)==engine.continual_history(old)
        assert copied.node_leaf_value(new)==engine.node_leaf_value(old)
        assert copied.node_is_terminal(new)==engine.node_is_terminal(old)
        oldkeys,oldchildren=engine.node_children(old);keys,children=copied.node_children(new)
        assert keys==oldkeys and children==[mapping[n] for n in oldchildren]
        if keys:
            assert blueprint[ni]==dict(zip(keys,engine.current_strategy(oi,keys),strict=True))
            for k in keys:
                assert copied.regret_get(ni,k)==copied.last_regret_get(ni,k)==0.
                assert copied.visit_count_get(ni,k)==copied.value_sum_get(ni,k)==copied.value_sq_sum_get(ni,k)==0.
                assert copied.last_strategy_get(ni,k)==0.
    assert fingerprint(engine,roots,side)==before
    assert copied.memory_stats()['n_nodes']==len(mapping)
    errors=[]
    for _ in range(6):
        tree=snapshot(copied,new_roots,[1/len(roots)]*len(roots),side)
        expected=analyse(tree)
        errors.append(native_check(copied,tree,expected)['maxError'])
    assert fingerprint(engine,roots,side)==before
    return copied,mapping,dict(passed=True,nodes=len(mapping),informationSets=len(infos),
        blueprintInformationSets=len(blueprint),maxCfrOracleError=max(errors),
        oldTreeUnchanged=True,freshRegrets=True,historyIdentityPreserved=True)


def contracts(seed):
    from research.continual_search.conditioning_v6 import contracts as conditioning_contracts
    semantic_contracts=conditioning_contracts()
    knowledge_contracts=knowledge.contracts()
    import chess
    import fow_rust
    from referee import FowBoard, observation, fow_moves
    # Export must preserve the original summation order, not just the action
    # set. A deliberately ill-conditioned distribution exercises this contract.
    ordered=fow_rust.EqEngine(*rng(seed+2))
    ordered.set_private_castling(True);ordered.set_seed_once(True)
    rid=ordered.add_root_from_fen(chess.STARTING_FEN);ordered.expand_node(rid,True)
    keys=ordered.node_children(rid)[0];info=ordered.node_infoset(rid)
    for k in keys:ordered.seed_regret(info,k,1.)
    ordered.seed_regret(info,keys[0],1e16)
    original_policy=dict(zip(keys,ordered.current_strategy(info,keys),strict=True))
    clone,pairs,policies=ordered.fork_continual([rid],*rng(seed+3))
    exported={i:dict(zip(ks,ps,strict=True)) for i,ks,ps in policies}
    assert exported[clone.node_infoset(dict(pairs)[rid])]==original_policy
    sorted_policy=dict(zip(sorted(keys),ordered.current_strategy(info,sorted(keys)),strict=True))
    reordered_difference=max(abs(original_policy[k]-sorted_policy[k]) for k in keys)
    assert reordered_difference>0., 'Fixture must expose reorder sensitivity'
    engine=fow_rust.EqEngine(*rng(seed));engine.set_private_castling(True);engine.set_seed_once(True)
    roots=[engine.add_root_from_fen(chess.STARTING_FEN) for _ in range(2)]
    # Same board occurrences stay separate, while equal information histories
    # legitimately share strategy. Distinct histories are never collapsed by FEN.
    for root in roots:
        engine.expand_node(root,True)
        keys,nodes=engine.node_children(root)
        for child in nodes[:2]:
            engine.expand_node(child,True)
            for grandchild in engine.node_children(child)[1][:2]:engine.expand_node(grandchild,True)
    for _ in range(3):engine.equilibrium_pass_reach_weighted(roots,True,[.5,.5])
    whole=Forest(snapshot(engine,roots,[.5,.5],True),'contracts')
    copied,mapping,result=audit_fork(engine,list(whole.layer(2)),True,seed+1)
    assert len(mapping)==len(set(mapping.values()))
    leaf=next(n for n in mapping.values() if not copied.node_children(n)[0] and not copied.node_is_terminal(n))
    board=FowBoard(copied.node_fen(leaf));legal={m.uci() for m in fow_moves(board)}
    expansion=copied.expand_node(leaf,True)
    from benchmarks.misty_blueprint_summary.summary import canonical_move
    actions={canonical_move(chess.Move(f,t,promotion=p or None),board).uci() for f,t,p,*_ in expansion}
    assert legal==actions
    for roots_bad in ([],[roots[0],roots[0]],[roots[0],engine.node_children(roots[0])[1][0]],[99999999]):
        try:engine.fork_continual(roots_bad,*rng(seed))
        except ValueError:pass
        else:raise AssertionError('Invalid frontier accepted')
    # Genuine observable transition on the fixture, with a known own action.
    first=engine.node_children(roots[0])[0][0]
    own=chess.Move(first&63,(first>>6)&63,promotion=((first>>12)&7) or None)
    board=FowBoard();o0=observation(board,True);board.push(own);o1=observation(board,True)
    child=engine.node_children(roots[0])[1][0];reply_key=engine.node_children(child)[0][0]
    board.push(chess.Move(reply_key&63,(reply_key>>6)&63,promotion=((reply_key>>12)&7) or None));o2=observation(board,True)
    filtered=condition(engine,roots,True,own.uci(),o0,o1,o2)
    assert filtered['current'] and len(filtered['current'])%2==0
    bad=list(o2);bad[0]='?' if bad[0]!='?' else '-'
    refused=condition(engine,roots,True,own.uci(),o0,o1,''.join(bad))
    assert not refused['current']
    return dict(passed=True,fork=result,conditioningSemantics=semantic_contracts,
                knowledge=knowledge_contracts,blueprintOrderPreserved=True,
                reorderedFloatDifference=reordered_difference,expandedLegalActions=len(actions),
                privateConditioning=True,equivalentRawEpDifferences=filtered['equivalentRawEpDifferences'],
                duplicateBoardHistoriesPreserved=True,invalidFrontiersRefused=True)


def private(plan,index,out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    import chess
    manifest=json.loads((ROOT/plan['manifest']).read_text());configure(manifest['stockfish'],enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1',FOW_INFORMATION_COST='0')
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    feature=json.loads((ROOT/plan['cases'][index]['path']).read_text())
    # Freeze the search BEFORE exposing either later observation to the bot.
    prefix=feature['ply']-2;side=feature['side']=='white'
    assert str(prefix) in feature['ownMoves']
    # Serialize only UCI startup after V6's real simultaneous-start failure.
    # Search/conditioning workers still run concurrently. No retries, longer
    # ready deadline, or time charged away from an actual game clock.
    import fcntl
    queued=time.monotonic();events=[]
    with (ROOT/plan['output']/'startup.lock').open('a') as startup_lock:
        fcntl.flock(startup_lock,fcntl.LOCK_EX)
        started=time.monotonic()
        def startup_stage(name):events.append(dict(name=name,seconds=time.monotonic()-started))
        try:
            controller=Controller(side,plan['privateSeed']+index,stage=startup_stage)
        except BaseException:
            save(out/'startup.json',dict(passed=False,seconds=time.monotonic()-started,
                waitSeconds=started-queued,stages=events,retried=False))
            raise
        else:
            save(out/'startup.json',dict(passed=True,seconds=time.monotonic()-started,
                waitSeconds=started-queued,stages=events,retried=False))
    captured=[];original=runtime.EqProxy
    class Passive(original):
        def __getattr__(self,name):
            method=super().__getattr__(name)
            if name!='equilibrium_pass_reach_weighted':return method
            def call(roots,perspective,weights):
                result=method(roots,perspective,weights)
                captured[:]=[self.engine,list(roots),perspective,list(weights)]
                return result
            return call
    try:
        for ply in range(prefix+1):
            if str(ply-1) in feature['ownMoves']:controller.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            controller.accept([feature['observations'][ply]])
        controller.enum.advance(time.monotonic()+plan['preparationSeconds'])
        assert controller.enum.native.finished() and not controller.enum.native.stats()[4] and controller.enum.size>0
        with patch.object(runtime,'EqProxy',Passive),patch.object(Path,'read_text',portable_read):
            move,decision=controller.play([],180.,2.,plan['iterations'])
        save(out/'decision.json',decision)
        assert captured and move in controller.history.legal_moves()
        audit_decision(decision,controller.history.current,feature['side']);audit_idle(decision)
        assert decision['source'] in ('search','search_checkpoint') and decision['uci']['hardKills']==decision['uci']['restarts']==0
        engine,roots,perspective,weights=captured
        tree=snapshot(engine,roots,weights,perspective);save(out/'before-tree.json',tree)
        before=fingerprint(engine,roots,side)
        transition=condition(engine,roots,side,feature['ownMoves'][str(prefix)],*feature['observations'][prefix:prefix+3])
        save(out/'transition.json',transition)
        result=dict(passed=True,id=feature['id'],prefixPly=prefix,sourceNodes=len(tree['nodes']),
            recordedOwnMove=feature['ownMoves'][str(prefix)],chosenProbeMove=move.uci(),
            retrospectiveForcedAction=True,privateHistoryOnly=True,playingPolicy=False,
            strengthEvidence=False,covered=bool(transition['current']))
        if transition['current']:
            forest=Forest(tree,'native-private')
            histories={n:engine.continual_history(n) for n in forest.nodes}
            rebase=knowledge.rebase(forest,histories,transition['frontier'],transition['current'],plan['knowledgeOrder'])
            oracle=knowledge.reference(forest,histories,transition['frontier'],transition['current'],plan['knowledgeOrder'])
            assert dict(rebase.distances)==oracle
            acting=forest.rebase(transition['frontier'],transition['current'],plan['knowledgeOrder'])
            assert set(acting.roots)<=set(rebase.roots)
            save(out/'knowledge.json',dict(order=plan['knowledgeOrder'],
                histories=histories,frontier=transition['frontier'],current=transition['current'],
                retained=list(rebase.roots),distances=dict(rebase.distances),
                actingOnlyRoots=list(acting.roots),nonactingIncluded=True,referenceAgrees=True))
            start=time.monotonic()
            copied,mapping,audit=audit_fork(engine,list(rebase.roots),side,plan['forkSeed']+index)
            result.update(nativeAudit=audit,transferAndAuditSeconds=time.monotonic()-start,
                knowledgeOrder=plan['knowledgeOrder'],bothPlayersKnowledge=True,
                extraRootsFromNonactingKnowledge=len(set(rebase.roots)-set(acting.roots)),
                currentRoots=len(transition['current']),counterfactualRoots=len(rebase.roots)-len(transition['current']),
                retainedNodes=len(rebase.nodes),retainedExpandedNodes=sum(bool(n.children) for n in rebase.nodes.values()))
            assert len(mapping)==len(rebase.nodes)
            save(out/'after-tree.json',snapshot(copied,[mapping[r] for r in rebase.roots],
                [1/len(rebase.roots)]*len(rebase.roots),side))
            result['withinSearchRecall']=Forest(tree,'native-private').recall_collisions()
            assert fingerprint(engine,roots,side)==before
        else:result['reason']='The old partial tree has no expanded history compatible with this actual private transition; no roots invented.'
        return result
    finally:controller.close()
