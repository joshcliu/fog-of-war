"""Fixed-work and private depletion checks for two explicit compositions."""
import argparse
from contextlib import nullcontext
from functools import partial
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def structural(plan):
    from benchmarks.misty_early_guard import composition_adapter as adapter
    from benchmarks.misty_early_guard.composition import controller_type
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    class Delegated(Exception):pass
    for family in ('shield','captor'):
        flags=plan['flags'][family];calls=[]
        def execute(path,args):calls.append((path,args));raise Delegated
        args=['--fallback-family',family,*flags]
        with patch.object(sys,'argv',[adapter.__file__,*args]),patch.object(adapter.os,'execv',execute):
            try:adapter.main()
            except Delegated:pass
            else:raise AssertionError('Disabled composition did not delegate')
        name='misty_king_shield' if family=='shield' else 'misty_hidden_captor'
        assert calls==[(sys.executable,[sys.executable,str(ROOT/'benchmarks'/name/'adapter.py'),*flags])]
        with patch.object(sys,'argv',[adapter.__file__,'--early-king-guard',*args]),patch.object(parent,'main') as main,patch.object(base,'Controller'):
            adapter.main();main.assert_called_once_with()
            assert base.Controller.func is controller_type(family)
            assert base.Controller.keywords['early_king_guard']
            assert all(f not in sys.argv for f in ('--fallback-family',family,'--early-king-guard','--hidden-captor','--king-shield'))
    return dict(passed=True,bothAdaptersDelegated=True,bothEnabledControllersSelected=True,strengthEvidence=False)


def check(plan,family,variant,mode,seed,stockfish,out):
    from benchmarks.misty_early_guard.composition import controller_type
    from benchmarks.misty_hidden_captor import integration
    from benchmarks.misty_king_shield import controller as shield
    from benchmarks.misty_hidden_captor import controller as captor
    module=shield if family=='shield' else captor
    replacement=partial(controller_type(family),early_king_guard=variant=='on')
    context=nullcontext() if variant=='parent' else patch.object(module,'Controller',replacement)
    with context:
        arm='parent' if family=='shield' else 'on'
        if mode=='depletion':
            result=integration.rollout(plan,0,arm,seed,stockfish,out)
        else:
            result=integration.normal(plan,arm,mode,seed,stockfish,out)
    if 'decision' in result:
        row=result['decision']
        assert row['kingGuard']['completed']
        if variant=='on':assert row['kingGuard']['computedBeforeSearch']
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path)
    p.add_argument('--mode');p.add_argument('--family');p.add_argument('--variant')
    p.add_argument('--seed',type=int);p.add_argument('--stockfish');p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.mode:
        result=structural(plan) if a.mode=='structural' else check(plan,a.family,a.variant,a.mode,a.seed,a.stockfish,a.output)
        print(json.dumps(result),flush=True);return
    with locked_job(a.plan) as job:
        assert json.loads((ROOT/plan['prerequisite']).read_text())['passed']
        assert sha(job.runtime['stockfish'])==job.runtime['stockfishSha256']
        results={}
        for attempt in plan['attempts']:
            folder=job.run(attempt['id'],[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),*attempt['args'],
                '--stockfish',job.runtime['stockfish'],'--output',job.out/attempt['id']],attempt['timeoutSeconds'])
            result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
            results[attempt['id']]=result
            if attempt['id'].endswith('-on') and 'fingerprint' in result:
                family=attempt['id'].split('-')[0]
                assert results[family+'-parent']['fingerprint']==results[family+'-off']['fingerprint']==result['fingerprint']
        for family in ('shield','captor'):
            traces=[json.loads((job.out/(family+'-depletion-'+v)/'continuation.json').read_text()) for v in ('parent','on')]
            assert [r['move'] for r in traces[0]['decisions']]==[r['move'] for r in traces[1]['decisions']]
            assert traces[0]['frames']==traces[1]['frames']
        save(job.out/'gate.json',dict(passed=True,processes=len(results),strengthEvidence=False,linuxValidated=False,
            results={k:{f:v for f,v in r.items() if f not in ('decision','fingerprint')} for k,r in results.items()}))


if __name__=='__main__':main()
