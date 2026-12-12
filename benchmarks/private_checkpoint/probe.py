"""Qualify exact private-belief restoration and record actual solved policy.

This does not clone a whole controller or label counterfactual action outcomes.
Stockfish, equilibrium state, blueprint and RNG are not restored by the belief API.
"""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from types import MethodType
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
START='rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')

def checkpoint(native, folder, name):
    import fow_rust
    start=time.perf_counter();blob=bytes(native.private_checkpoint());write=time.perf_counter()-start
    start=time.perf_counter();restored=fow_rust.BoundedBelief.from_private_checkpoint(blob);read=time.perf_counter()-start
    assert bytes(restored.private_checkpoint())==blob
    assert native.stats()==restored.stats() and native.scheduling_stats()==restored.scheduling_stats()
    assert native.batch_stats()==restored.batch_stats() and native.audit_queue() and restored.audit_queue()
    record=dict(bytes=len(blob),sha256=sha(blob),writeSeconds=write,readSeconds=read,
        stats=list(native.stats()),scheduling=list(native.scheduling_stats()),batches=list(native.batch_stats()))
    if folder is not None:
        with (folder/(name+'.bin')).open('xb') as f:f.write(blob)
        save(folder/(name+'.json'),record)
    return restored,record

def contracts(seed,folder):
    import fow_rust
    # Large retained set exercises the actual production cap and clocks/EP fields.
    sizes=(0,1,32,262144);reports=[]
    for n in sizes:
        fens=[f'4k3/8/8/8/8/8/8/4K3 w - - {i} 1' for i in range(n)]
        native=fow_rust.BoundedBelief(fens,True,262144,seed)
        clone,row=checkpoint(native,folder,'synthetic-'+str(n));assert clone.size()==n
        if n:assert clone.get_by_index([0,n-1])==native.get_by_index([0,n-1])
        reports.append(row)
    special=['r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 17 22',START]
    native=fow_rust.BoundedBelief(special,True,1,seed)
    clone,row=checkpoint(native,folder,'truncated');assert row['stats'][4]
    assert native.get_by_index([0])==clone.get_by_index([0]);reports.append(row)
    blob=bytes(native.private_checkpoint());bad=[b'',blob[:8],blob[:-1],blob+b'X',b'BADVERS!'+blob[8:]]
    for i in (8,20,len(blob)//2,len(blob)-9):
        b=bytearray(blob);b[i]^=1;bad.append(bytes(b))
    # Reject invalid capacity with a valid (non-authenticating) checksum.
    b=bytearray(blob[:-8]);b[9:17]=(262145).to_bytes(8,'little');h=0xcbf29ce484222325
    for v in b:h=((h^v)*0x100000001b3)&((1<<64)-1)
    bad.append(bytes(b)+h.to_bytes(8,'little'))
    rejected=0
    for b in bad:
        try:fow_rust.BoundedBelief.from_private_checkpoint(b)
        except ValueError:rejected+=1
        else:raise AssertionError('Malformed checkpoint accepted')
    assert max(r['writeSeconds']+r['readSeconds'] for r in reports)<=5.,'Checkpoint too expensive for offline branching'
    return dict(passed=True,rejected=rejected,reports=reports,maximumSize=max(r['bytes'] for r in reports))

def exercise_pending(events,side,seed,folder):
    import fow_rust
    reports=[];continued=0;intra=0;transfers=0;partial=0
    # Tiny cap deliberately stresses pruning; production cap stresses queues.
    for cap in (32,262144):
        native=fow_rust.BoundedBelief([START],side,cap,seed)
        for index,event in enumerate(events):
            native.append(*event)
            blob=bytes(native.private_checkpoint())
            clone,row=checkpoint(native,None,'unused')
            transfers+=int(native.size()==0 and not native.finished())
            # One work item at a time forces resumptions inside move enumeration.
            for _ in range(64):
                if native.finished():break
                assert native.advance(1.,1)==clone.advance(1.,1)
                assert bytes(native.private_checkpoint())==bytes(clone.private_checkpoint())
                continued+=1
            pending=not native.finished();partial+=int(pending)
            # Validate clone isolation by advancing only the copy.
            saved=bytes(native.private_checkpoint())
            clone.advance(1.,1)
            assert bytes(native.private_checkpoint())==saved
            # Inspect the explicit queue cursor via the independent decoder.
            from benchmarks.private_checkpoint.wire import decode
            decoded=decode(saved);intra+=sum(x['nextMove']>0 for x in decoded['pending'])
            reports.append(dict(capacity=cap,event=index,bytes=len(saved),sha256=sha(saved),
                pending=pending,worlds=native.size(),cursorCount=sum(x['nextMove']>0 for x in decoded['pending'])))
            if index==len(events)-1:
                with (folder/f'pending-{cap}.bin').open('xb') as f:f.write(saved)
    assert continued and transfers and intra,'Did not exercise in-flight replay cursor'
    return dict(passed=True,continuedQuanta=continued,transferSnapshots=transfers,
        partialSnapshots=partial,nonzeroCursors=intra,reports=reports)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--arm',choices=['frozen','parent','off','checkpoint'],default='checkpoint')
    ap.add_argument('--stage',choices=['fingerprint','contracts','private'],required=True);ap.add_argument('--index',type=int)
    args=ap.parse_args();plan=json.loads(args.plan.read_text());payload=ROOT/plan['payload']
    source=payload/'correctness' if args.arm=='frozen' else ROOT/plan['build']/('parent' if args.arm=='parent' else 'candidate')
    sys.path[:0]=[str(source/'native'),str(source/'source/src'),str(payload),str(payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import fow_rust.fow_rust as native
    save(args.output/'identity.json',dict(native=str(Path(native.__file__).resolve()),sha256=sha(Path(native.__file__).read_bytes())))
    if args.stage=='fingerprint':
        from benchmarks.public_prior.contracts import fingerprint
        save(args.output/'result.json',fingerprint(plan['seed']));return
    if args.stage=='contracts':save(args.output/'result.json',contracts(plan['seed'],args.output));return
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.public_prior.features import prefix
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_partial_refinement.analysis import snapshot
    from benchmarks.readout_response.analysis import fingerprint
    configure(payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    case=plan['cases'][args.index];raw=(ROOT/case['replay']).read_bytes();assert sha(raw)==case['sha256']
    private=prefix(json.loads(raw),case['side'],case['ply']);save(args.output/'private.json',private)
    controller=None;captured=[];records=[]
    original=runtime.EqProxy
    class Passive(original):
        def __getattr__(self,name):
            method=super().__getattr__(name)
            if name!='equilibrium_pass_reach_weighted':return method
            def call(roots,side,weights):
                result=method(roots,side,weights);captured[:]=[self.engine,list(roots),side,list(weights)];return result
            return call
    try:
        with startup_slot(ROOT/plan['output']/'startup-slots',2,args.output/'startup.jsonl',args.arm,300):
            controller=Controller(case['side']=='white',case['seed'],catastrophe_shortcircuit=True)
        deadline=time.monotonic()+plan['restoreSeconds']
        for ply,view in enumerate(private['observations']):
            if str(ply-1) in private['ownMoves']:controller.own=chess.Move.from_uci(private['ownMoves'][str(ply-1)])
            controller.accept([view]);controller.enum.advance(deadline)
            assert controller.enum.native.finished(),'Private prefix did not finish'
        assert controller.history.current==private['features']['view'] and controller.own is None
        assert sorted(m.uci() for m in controller.history.legal_moves())==private['features']['legal']
        pending=None
        if args.arm=='checkpoint':
            pending=exercise_pending(controller.enum.events,case['side']=='white',case['seed'],args.output)
            controller.enum.native,row=checkpoint(controller.enum.native,args.output,'pre-decision');records.append(row)
        if not controller.enum.size:
            save(args.output/'result.json',dict(passed=True,available=False,pending=pending,checkpoints=records));return
        engine=controller.strategy._engine
        def retain_input(engine,move,*a,**kw):return move
        # Same diagnostic-only isolation in every arm, not a change to gameplay.
        engine._commit_material_check=MethodType(retain_input,engine)
        engine._catastrophe_prune=MethodType(retain_input,engine)
        context=patch.object(runtime,'EqProxy',Passive) if args.arm=='checkpoint' else nullcontext()
        with patch.object(runtime,'budget',lambda c,i:plan['decisionSeconds']),context:
            move,row=controller.play([],180.,2.,fixed_iterations=plan['iterations'])
        save(args.output/'turn.json',dict(move=move.uci(),row=row))
        assert row['source']=='search' and move in controller.history.legal_moves()
        assert row['iterations']==plan['iterations'] and not row['searchInterrupted'] and not row['error']
        assert row['uci']['hardKills']==row['uci']['restarts']==0 and not row['guards']
        assert row['decisionSeconds']<=plan['decisionSeconds']+.15
        sol=engine.last_solution
        fixed=dict(move=move.uci(),roots=row['roots'],policy={m.uci():p for m,p in sol.strategy_at_root.items()},
            historicalValues={m.uci():v for m,v in sol.action_values_at_root.items()},value=sol.value_at_root,
            iterations=sol.iterations,treeNodes=row['treeNodes'],digest=row['digest'],rng=repr(engine.rng.getstate()))
        target=None
        if args.arm=='checkpoint':
            assert len(captured)==4 and runtime.CURRENT is None
            native_tree,roots,side,weights=captured;before=fingerprint(native_tree,roots,side)
            tree=snapshot(native_tree,roots,weights,side);save(args.output/'tree.json',tree)
            keys=native_tree.node_children(roots[0])[0];info=native_tree.node_infoset(roots[0])
            actual={engine.rules.decode_action_key(k).uci():p for k,p in zip(keys,native_tree.current_strategy(info,keys),strict=True)}
            assert actual==fixed['policy'] and abs(sum(actual.values())-1)<1e-9
            assert set(actual)<=set(private['features']['legal'])
            assert before==fingerprint(native_tree,roots,side),'Observer mutated search'
            _,state=checkpoint(controller.enum.native,args.output,'post-decision');records.append(state)
            target=dict(schema='private-decision-v1',features=private['features'],privateEvents=controller.enum.events,
                beliefCheckpoint='post-decision.bin',beliefSha256=state['sha256'],digest=controller.enum.digest,
                actionNames={str(k):engine.rules.decode_action_key(k).uci() for k in keys},
                policy=actual,committedAction=move.uci(),historicalValues=fixed['historicalValues'],
                currentChildren=native_tree.root_child_values(roots,side),lastPassWeights=weights,
                engineRngAfter=engine.rng.getstate(),wholeControllerRestorable=False,
                solvedPolicyIsNotHistoricalArgmax=True,postDecisionObserver=True)
            save(args.output/'target.json',target)
        save(args.output/'result.json',dict(passed=True,available=True,arm=args.arm,fixed=fixed,
            pending=pending,checkpoints=records,policyTargetRecorded=target is not None,
            strengthEvidence=False,wholeControllerRestorable=False))
    finally:
        if controller is not None:controller.close()

if __name__=='__main__':main()
