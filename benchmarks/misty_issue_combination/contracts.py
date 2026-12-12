"""Remote regression contracts for the isolated overlay, without engine work."""
import argparse
import ast
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_issue_combination.controlled_growth import prepare_texts, configure_engine, RUNTIME_ADDITION


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); contents=prepare_texts(a.source)
    for text in contents.values(): ast.parse(text)
    module={};exec(RUNTIME_ADDITION,module)
    module.update(CURRENT=None,MAX_TREE_NODES=8192)
    def forbidden(): raise AssertionError('Default-off inspected the tree')
    assert module['issue5_expansion_allowed'](SimpleNamespace(tree_kluss_sizes=forbidden))
    cases=0
    for nodes in (0,7936,7937,8192):
        module['ISSUE5_CONTROLLED_GROWTH']=True;turn=SimpleNamespace();module['CURRENT']=turn
        engine=SimpleNamespace(tree_kluss_sizes=lambda:(nodes,0))
        allowed=module['issue5_expansion_allowed'](engine)
        assert allowed==(nodes+256<=8192)
        if not allowed:
            assert turn.issue5_growth_frozen_nodes==nodes
            assert not module['issue5_expansion_allowed'](SimpleNamespace(tree_kluss_sizes=forbidden))
        module['CURRENT']=SimpleNamespace()
        assert module['issue5_expansion_allowed'](SimpleNamespace(tree_kluss_sizes=lambda:(1,0)))
        cases+=1
    module['CURRENT']=None
    try:module['issue5_expansion_allowed'](SimpleNamespace(tree_kluss_sizes=forbidden))
    except RuntimeError:cases+=1
    else:raise AssertionError('Enabled outside a bounded turn')
    engine=SimpleNamespace(_expansion_budget=2000,_kluss_soft=None)
    runtime=SimpleNamespace(ISSUE5_CONTROLLED_GROWTH=False,CURRENT=None)
    before=copy.deepcopy((vars(engine),vars(runtime)))
    configure_engine(engine,runtime,enabled=False)
    assert before==(vars(engine),vars(runtime));cases+=1
    configure_engine(engine,runtime,enabled=True)
    assert (engine._expansion_budget,engine._kluss_soft,runtime.ISSUE5_CONTROLLED_GROWTH)==(100,True,True);cases+=1
    try:configure_engine(engine,runtime,enabled=True)
    except ValueError:cases+=1
    else:raise AssertionError('Duplicate activation accepted')
    for bad in [(999,None),(2000,True)]:
        try:configure_engine(SimpleNamespace(_expansion_budget=bad[0],_kluss_soft=bad[1]),SimpleNamespace(ISSUE5_CONTROLLED_GROWTH=False,CURRENT=None),enabled=True)
        except ValueError:cases+=1
        else:raise AssertionError('Nonparent accepted')
    a.output.write_text(json.dumps(dict(passed=True,contracts=cases,engineWork=False,defaultOff=True),indent=2)+'\n')


if __name__=='__main__':main()
