"""Linux wire and adapter checks for the independent scheduling repair."""
import argparse
from functools import partial
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from benchmarks.sketch5_parallel import save


def structural(flags):
    from benchmarks.misty_early_guard import adapter
    from benchmarks.misty_early_guard.controller import Controller
    from benchmarks.misty_resolve_throughout import adapter as parent
    from benchmarks.misty_deadline_contract import adapter as base
    class Delegated(Exception): pass
    calls=[]
    def execute(path,args): calls.append((path,args)); raise Delegated
    with patch.object(sys,'argv',[adapter.__file__,*flags]), patch.object(adapter.os,'execv',execute):
        try: adapter.main()
        except Delegated: pass
        else: raise AssertionError('Disabled adapter failed to delegate')
    assert calls==[(sys.executable,[sys.executable,str(ROOT/'benchmarks/misty_idle_budget/adapter.py'),*flags])]
    with patch.object(sys,'argv',[adapter.__file__,'--early-king-guard',*flags]), patch.object(parent,'main') as main, patch.object(base,'Controller'):
        adapter.main(); main.assert_called_once_with()
        assert isinstance(base.Controller,partial) and base.Controller.func is Controller
        assert base.Controller.keywords==dict(early_king_guard=True)
        assert '--early-king-guard' not in sys.argv and '--idle-belief-budget' not in sys.argv
    return dict(passed=True,defaultOffExecDelegation=True,enabledControllerSelected=True,strengthEvidence=False)


def game(plan,color,seed,stockfish,out):
    from referee import run_match
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_soft_selection.guard_contract import audit_row
    paths=[out/'candidate.jsonl',out/'parent.jsonl']
    commands=[[sys.executable,str(ROOT/'benchmarks/misty_early_guard/adapter.py'),
               *plan['flags'],*(['--early-king-guard'] if i==0 else []),'--seed',str(seed+i*1000000),
               '--stockfish',stockfish,'--metrics',str(paths[i])] for i in range(2)]
    ordered=commands if color=='white' else commands[::-1]
    save(out/'commands.json',ordered)
    spec=plan['wire']
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'])
    save(out/'replay.json',replay)
    audit=dict(passed=False,strengthEvidence=False)
    try:
        assert replay['result']!='*' and not replay.get('failedSide'),replay['reason']
        rows=[[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
        sides=[color,'black' if color=='white' else 'white']
        audit['startup']=audit_protocol(replay,dict(zip(sides,rows)),{s:'bounded-misty' for s in sides},spec)
        for index,group in enumerate(rows):
            for row in group:
                audit_idle(row)
                if row['source']!='book': audit_row(row)
                if index==0 and row['source'].startswith('search'):
                    assert row['kingGuard']['computedBeforeSearch']
        audit.update(passed=True,seed=seed,color=color,plies=len(replay['frames'])-1,
            result=replay['result'],reason=replay['reason'],candidateSearchDecisions=sum(r['source'].startswith('search') for r in rows[0]),
            candidateEmergencyDecisions=sum(r['source']=='emergency' for r in rows[0]),
            parentEmergencyDecisions=sum(r['source']=='emergency' for r in rows[1]))
    except BaseException as error:
        audit['error']=repr(error);raise
    finally: save(out/'audit.json',audit)
    return audit


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--structural',action='store_true');p.add_argument('--seed',type=int)
    p.add_argument('--color');p.add_argument('--stockfish');p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    result=structural(plan['flags']) if a.structural else game(plan,a.color,a.seed,a.stockfish,a.output)
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
