"""Exercise actual controller publication after an injected guard/deadline stop."""
import json
from pathlib import Path
import sys
import time
from types import MethodType

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

plan_path, mode, output = sys.argv[1:]
plan=read(ROOT/plan_path)
source=ROOT/plan['work']/'source/src'
parent=ROOT/plan['parentWork']
package=parent/'package'
sys.path[:0]=[str(source),str(parent/'fast/native'),str(package),str(package/'vendor/mit-starter')]
import fow_bounded as runtime
from benchmarks.misty_catastrophe_shortcircuit import policy
from benchmarks.compiled_reach.growth_probe import decision

Parent=policy.Controller
if mode=='guard':
    class Controller(Parent):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            engine=self.strategy._engine
            raw=engine._commit_material_check.__wrapped__
            calls=0
            def injected(obj,move,*a,**k):
                nonlocal calls
                calls+=1
                if calls>1:
                    raise runtime.BudgetExpired('injected late guard deadline')
                return raw(obj,move,*a,**k)
            engine._commit_material_check=MethodType(runtime.bounded_guard(injected),engine)
    policy.Controller=Controller
elif mode=='expansion':
    class Controller(Parent):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            evaluator=self.strategy._engine._stockfish
            original=evaluator.evaluate_children
            def cancelled(*args,**kwargs):
                if getattr(runtime.CURRENT,'fully_checked_decision',None):
                    raise runtime.BudgetExpired('injected later evaluator cancellation')
                return original(*args,**kwargs)
            evaluator.evaluate_children=cancelled
    policy.Controller=Controller
elif mode=='late_commit':
    original=runtime.commit_stage
    def expire_after_new_commit(name,move):
        kept=getattr(runtime.CURRENT,'fully_checked_decision',None)
        if kept is not None and move!=kept['move']:
            runtime.CURRENT.deadline=runtime.CURRENT.search_deadline=time.monotonic()-1.
        return original(name,move)
    runtime.commit_stage=expire_after_new_commit
elif mode=='hard':
    prime=runtime.prime_complete_decision
    def stop_after_checkpoint(solution):
        prime(solution)
        if getattr(runtime.CURRENT,'fully_checked_decision',None):
            runtime.CURRENT.deadline=runtime.CURRENT.search_deadline=time.monotonic()-1.
    runtime.prime_complete_decision=stop_after_checkpoint
else:
    raise ValueError(mode)

result=decision(plan,'growth',ROOT/plan['cases'][0])
row=result['turn']; kept=result['checkpoint']
assert kept['fullyCheckedMove']==row['move']
if mode!='expansion': assert kept['usedCheckedCheckpoint']
assert kept['fullyCheckedIterations']>=1 and row['move'] in result['legal']
if mode=='guard':
    assert row['guardIncomplete'] and row['error'] is None
elif mode=='expansion':
    assert row['searchInterrupted'] and row['error'] is None
else:
    assert row['source']=='search_checkpoint' and 'deadline' in row['error']
assert row['uci']['hardKills']==row['uci']['restarts']==0
save(ROOT/output,dict(passed=True,mode=mode,result=result,scriptSha256=sha(Path(__file__)),commitMetadataMatches=(row['commits'][-1][1]==row['move'])))
