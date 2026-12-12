"""Private-history, two-turn integration probes; no scored games."""
import json
import math
import os
from pathlib import Path
import time
from unittest.mock import patch

from benchmarks.misty_reachability.local import ROOT,save,sha


def prepare(plan,out):
    folder=out/'private';folder.mkdir();cases=[];skipped=[]
    for stream in plan['streams']:
        rows=[json.loads(x) for x in (ROOT/stream['metrics']).read_text().splitlines()]
        eligible=[r for r in rows if r['source']=='search' and not r['error']
                  and r['enumerationComplete'] and not r['truncated']
                  and r['currentWorlds']>=1024 and r['ply']<=40]
        if not eligible:skipped.append(stream['id']);continue
        row=eligible[0];last=row['ply']+2;views={};own={}
        for event in json.loads((ROOT/stream['replay']).read_text())['protocol']['events']:
            if event['side']!=stream['side'] or event['ply']>last:continue
            text=event['text'];ply=event['ply']
            if event['direction']=='input' and len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                assert ply not in views;views[ply]=text
            elif event['direction']=='output' and text.startswith('move ') and ply<last:
                assert str(ply) not in own;own[str(ply)]=text.split()[1]
        assert set(views)==set(range(last+1)) and str(row['ply']) in own
        case=dict(id=stream['id'],side=stream['side'],ply=row['ply'],expectedSize=row['currentWorlds'],
                  observations=[views[i] for i in range(last+1)],ownMoves=own,privateInputsOnly=True)
        path=folder/(stream['id']+'.json');save(path,case);cases.append(dict(path=str(path.relative_to(ROOT)),sha256=sha(path)))
    save(out/'private-seal.json',dict(cases=cases,skipped=skipped,outcomeFiltered=False,
         selection='First exact/untruncated searched decision with N>=1024 and ply<=40, in each of eight declared unused-for-cost streams.',
         refereeTruthUsed=False))


def contracts():
    from dataclasses import dataclass
    from types import SimpleNamespace
    from benchmarks.misty_information_cost.objective import context,physical_previous_value
    @dataclass
    class Snapshot:
        coverage:str='exact'
        endpoint:int=5
        digest:str='private'
    class Enum:
        size=100
        snapshot=Snapshot()
        flags=(True,False)
        def validate(self,s):assert s is self.snapshot
        @property
        def native(self):return self
        def stats(self):return (100,100,0,*self.flags)
    enum=Enum();e=SimpleNamespace(enumerator=enum,carryover_subtree=False,carryover_infosets=False,gadget_iterative=True)
    with patch.dict(os.environ,{'FOW_EQ_SEED_ONCE':'1','FOW_EQ_CF_REACH':'1','FOW_INFORMATION_COST':'1'}):
        assert context(e)['eligible']
        for coverage,finished,truncated,size in [('retained',True,True,100),('partial',False,False,100),('exact',True,False,0)]:
            enum.snapshot=Snapshot(coverage);enum.flags=(finished,truncated);enum.size=size
            s=context(e);assert not s['eligible'] and s['fullSize'] is None and not s['applied']
        for field in ('carryover_subtree','carryover_infosets'):
            setattr(e,field,True)
            try:context(e)
            except ValueError:pass
            else:raise AssertionError('unsupported carryover accepted')
            setattr(e,field,False)
    import chess
    moves=[chess.Move.from_uci(s) for s in ('e2e4','d2d4')]
    sol=SimpleNamespace(value_at_root=.1,strategy_at_root=dict(zip(moves,[.25,.75])),
                        action_values_at_root=dict(zip(moves,[.4,0.])))
    state=dict(applied=True,actionCosts={'e2e4':.02,'d2d4':.01})
    assert abs(physical_previous_value(sol,state)-.1125)<1e-12
    assert physical_previous_value(sol,state)==physical_previous_value(sol,state)
    assert physical_previous_value(sol,None)==.1
    return dict(passed=True,unknownSizeDisabled=True,unsupportedCarryoverRejected=True,physicalValueAccounting=True)


def probe(plan,index,mode,out):
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_information_cost import objective
    manifest=json.loads((ROOT/plan['manifest']).read_text());configure(manifest['stockfish'],enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    if mode not in ('parent','off','one'):os.environ['FOW_INFORMATION_COST']='1'
    item=json.loads((ROOT/plan['output']/'private-seal.json').read_text())['cases'][index]
    assert sha(ROOT/item['path'])==item['sha256']
    feature=json.loads((ROOT/item['path']).read_text());side=feature['side']=='white'
    seed=plan['privateSeed']+index
    c=Controller(side,seed);rows=[];fingerprints=[];states=[];events=[]
    original_proxy=runtime.EqProxy;original_checkpoint=runtime.checkpoint
    latest_values=[];gadget_reads=[]
    import fow_chess.cfr.gt_cfr as solver
    original_gadget=solver.ResolveGadget
    class CheckedGadget(original_gadget):
        def update(self,values):
            assert list(values)==[-v for v in latest_values[-1]],'Gadget was not given current adjusted values'
            gift=tuple(self._gift);answer=super().update(values);assert tuple(self._gift)==gift
            gadget_reads.append(list(values));return answer
    class Observed(original_proxy):
        def __getattr__(self,name):
            call=super().__getattr__(name)
            if not callable(call):return call
            def observed(*args,**kw):
                if name=='expand_node':
                    assert self.engine.node_children(args[0])==([],[]),'Double expansion'
                answer=call(*args,**kw)
                if name=='root_node_values':latest_values.append(list(answer))
                if name=='set_root_information_costs':events.append(dict(kind='priced',roots=len(args[0])))
                if mode=='root-cancel' and name=='expand_node' and not events:
                    runtime.CURRENT.search_deadline=time.monotonic()-.001
                return answer
            return observed
    def checkpoint(solution):
        original_checkpoint(solution)
        if mode=='checkpoint-cancel':runtime.CURRENT.search_deadline=time.monotonic()-.001
    original_collect=objective.collect
    def zero_collect(*args):
        result=original_collect(*args)
        for r in result:r['thesisCost']=0.
        return result
    def accept_until(start,end):
        for ply in range(start,end+1):
            if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([feature['observations'][ply]])
    try:
        accept_until(0,feature['ply'])
        preparation=time.monotonic();c.enum.advance(preparation+plan['preparationSeconds'])
        assert c.enum.native.finished() and not c.enum.native.stats()[4]
        assert c.enum.size==feature['expectedSize'],'Reconstructed exact support differs from historical count'
        preparation=time.monotonic()-preparation
        with patch.object(runtime,'EqProxy',Observed),patch.object(runtime,'checkpoint',checkpoint),\
             patch.object(solver,'ResolveGadget',CheckedGadget),patch.object(Path,'read_text',portable_read),\
             patch.object(objective,'collect',zero_collect if mode=='zero' else original_collect):
            for turn_index in range(1 if mode in ('one','on-one','zero','root-cancel','checkpoint-cancel') else 2):
                if turn_index:
                    accept_until(feature['ply']+1,feature['ply']+2)
                    c.enum.advance(time.monotonic()+plan['preparationSeconds'])
                    assert c.enum.native.finished() and not c.enum.native.stats()[4]
                iterations=1 if mode in ('one','on-one','zero') else plan['iterations']
                move,row=c.play([],180.,2.,iterations)
                state=getattr(c.strategy._engine,'last_information_cost',None)
                state=None if state is None else json.loads(json.dumps(state))
                rows.append(row);states.append(state)
                assert move in c.history.legal_moves()
                assert row['decisionSeconds']<=row['budgetSeconds']+.1
                assert row['treeNodes']<=8192 and len(row['roots'])<=32
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                audit_decision(row,c.history.current,feature['side']);audit_idle(row)
                sol=c.strategy._engine.last_solution
                if mode=='root-cancel':
                    assert not events and not state['completeRootPricing']
                    assert row['source']=='emergency' and row['iterations']==0
                    assert not row['completedPolicyRetained'];continue
                assert row['source']=='search' and not row['error']
                if mode=='checkpoint-cancel':assert row['searchInterrupted'] and row['iterations']==1
                else:assert not row['searchInterrupted'] and row['iterations']==iterations
                if state is not None and state['eligible']:
                    assert state['applied'] and state['completeRootPricing']
                    assert state['pricingSeconds']<=plan['maxPricingSeconds']
                    expected=sol.value_at_root+math.fsum(p*state['actionCosts'][m.uci()]
                        for m,p in sol.strategy_at_root.items() if m in sol.action_values_at_root)
                    assert abs(c.strategy._engine.gadget_blueprint._prev_value-expected)<1e-12
                    assert state['physicalRootValue']==expected
                fingerprints.append(dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
                    treeNodes=row['treeNodes'],policy={m.uci():p for m,p in sol.strategy_at_root.items()},
                    actionValues={m.uci():v for m,v in sol.action_values_at_root.items()},
                    blueprintPrevious=c.strategy._engine.gadget_blueprint._prev_value,
                    rng=repr(c.strategy._engine.rng.getstate()),risk=row['kingGuard'].get('counts'),
                    riskValues=row['kingGuard'].get('values'),endpoint=row['endpoint'],digest=row['digest']))
        save(out/'decisions.json',rows);save(out/'information-cost.json',states)
        return dict(passed=True,id=feature['id'],mode=mode,fingerprints=fingerprints,
                    pricingCalls=len(events),gadgetUpdates=len(gadget_reads),preparationSeconds=preparation,
                    states=states,relativeEndpointOnly=False,privateInputsOnly=True,
                    forcedRecordedContinuation=True,fullGameStrengthEvidence=False,newGames=0)
    finally:c.close()
