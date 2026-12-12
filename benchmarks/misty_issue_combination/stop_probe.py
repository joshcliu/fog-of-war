"""Observe the failed parent's stop without changing the original preflight."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_issue_combination import probe
from benchmarks.misty_issue_combination.trace import Trace


class StopTrace(Trace):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.stops=[];self.original_check=self.runtime.check

    def install(self):
        super().install();parent_get=self.runtime.EqProxy.__getattr__
        def get(proxy,name):
            target=parent_get(proxy,name)
            if not callable(target):return target
            def call(*args,**kwargs):
                try:return target(*args,**kwargs)
                except self.runtime.BudgetExpired as error:
                    self.stops.append(dict(operation=name,reason=str(error),
                        nodes=int(proxy.engine.tree_kluss_sizes()[0])))
                    raise
            return call
        self.runtime.EqProxy.__getattr__=get

    def report(self):
        return dict(**super().report(),stops=self.stops)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=('parent','off'),required=True);p.add_argument('--seed-index',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();plan=json.loads(a.plan.read_text())
    original=json.loads((ROOT/plan['parentProtocol']).read_text())
    original['fixedCases'][3]['seed']=plan['seeds'][a.seed_index]
    probe.Trace=StopTrace
    try:
        result=probe.run(original,a.arm,'fixed',3,a.output)
        result=dict(passed=True,completedOriginal512=True,observedAssertion=False,
            fingerprint=result['fingerprint'],before=result['before'],trace=result['trace'],
            interrupted=False,probeOutcome='completed',privateInputsOnly=True,strengthEvidence=False)
    except AssertionError as error:
        tb=error.__traceback__;frame=None
        while tb is not None:
            if tb.tb_frame.f_code.co_filename==probe.__file__ and tb.tb_frame.f_code.co_name=='decision':
                frame=tb.tb_frame
            tb=tb.tb_next
        if frame is None:raise
        d=frame.f_locals
        # Only the exact fixed-iteration completion assertion is diagnosed.
        # Other failed invariants still fail this diagnostic.
        assert 'fp' in d and 'turn' in d and 'trace' in d
        assert d['stage']=='fixed' and (d['fp']['iterations']!=original['fixedIterations'] or d['turn'].interrupted)
        assert d['turn'].king_guard['completed'] and d['move'] in d['legal']
        result=dict(passed=True,completedOriginal512=False,observedAssertion=True,
            originalAssertion='fixed512 completion/interruption contract',fingerprint=d['fp'],before=d['before'],
            trace=d['trace'].report(),interrupted=d['turn'].interrupted,
            probeOutcome='original completion assertion failed; diagnostic captured',
            privateInputsOnly=True,strengthEvidence=False)
    result.update(arm=a.arm,seed=plan['seeds'][a.seed_index],originalPreflightRemainsFailed=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
