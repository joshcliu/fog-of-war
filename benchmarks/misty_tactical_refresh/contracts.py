"""Remote-only primitive validation. No playing adapter or strength claim."""
import argparse
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh import transaction as tx

FENS = (
    'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1',
    'rnbqkb1r/pppppppp/5n2/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 1 2',
)


def expect_error(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('Invalid operation accepted')


def engine(seed):
    import fow_rust
    state = random.Random(seed).getstate()[1]
    e = fow_rust.EqEngine(list(state[:624]), state[624])
    e.set_private_castling(True)
    e.set_seed_once(True)
    roots = [e.add_root_from_fen(fen) for fen in FENS]
    children = []
    for root in roots:
        row = e.expand_node(root, True)
        e.seed_expansion(root, [0.1 + i / 100 for i in range(len(row))], True)
        children.append([x[3] for x in row])
    for _ in range(128):
        e.equilibrium_pass_reach_weighted(roots, True, [1.] * len(roots))
    return e, roots, children


def fingerprint(e, roots):
    count = int(e.tree_kluss_sizes()[0])
    nodes, infosets = [], {}
    for node in range(count):
        keys, children = e.node_children(node)
        infoset = e.node_infoset(node)
        nodes.append(dict(id=node, fen=e.node_fen(node), terminal=e.node_is_terminal(node),
            value=e.node_leaf_value(node), keys=keys, children=children, infoset=infoset))
        if keys:
            infosets[str(infoset)] = dict(strategy=e.current_strategy(infoset, keys),
                visits=e.visits_get(infoset), keys=keys,
                actions=[[e.regret_get(infoset,k), e.last_regret_get(infoset,k),
                    e.last_strategy_get(infoset,k), e.value_sum_get(infoset,k),
                    e.value_sq_sum_get(infoset,k), e.visit_count_get(infoset,k)] for k in keys])
    return dict(nodes=nodes, infosets=infosets, rootValues=e.root_child_values(roots, True))


def pure_contracts():
    checks = []
    exact = tx.parse_score('info depth 4 seldepth 8 score cp -140 nodes 200 pv a2a3')
    assert tx.usable_score(exact)
    assert tx.normalized(exact,to_move=False,perspective=True,scale=500) == math.tanh(140/500)
    assert tx.normalized(exact,to_move=True,perspective=True,scale=500) == math.tanh(-140/500)
    checks.append('both utility perspectives')
    for text in ('info depth 3 score cp 20', 'info depth 4 score cp 20 lowerbound',
                 'info depth 8 score cp -20 upperbound', 'info depth 4 score cp nope',
                 'info depth 4 multipv 2 score cp 20', 'bestmove e2e4', 'info depth 4 nodes 20'):
        assert not tx.usable_score(tx.parse_score(text)), text
    checks.append('shallow, bounded, malformed and unscored UCI lines rejected')
    assert tx.normalized(tx.parse_score('info depth 4 score mate 0'),
        to_move=True,perspective=True,scale=500)<-.99
    checks.append('mate-zero sign')
    key = tx.cache_key(FENS[0],True,scale=500,engine_identity='frozen-SF14:hash1:threads1')
    assert key != (FENS[0],True)
    assert key != tx.cache_key(FENS[0],False,scale=500,engine_identity='frozen-SF14:hash1:threads1')
    assert key != tx.cache_key(FENS[0],True,scale=100,engine_identity='frozen-SF14:hash1:threads1')
    assert key != tx.cache_key(FENS[0].replace('0 1','1 1'),True,scale=500,
        engine_identity='frozen-SF14:hash1:threads1')
    checks.append('depth-1, perspective, scale and move-counter cache isolation')
    assert tx.refresh_deadline(10,10.35) is None
    assert abs(tx.refresh_deadline(10,11)-10.2)<1e-9
    assert tx.refresh_deadline(10,15)==10.5
    assert not tx.policy_ready(32,1) and tx.policy_ready(33,1)
    checks.append('refresh deadline and re-solve reservation')
    assert tx.select_actions({'a':.8,'b':.2}, {'c':3,'d':9,'e':5},
        {'a','b','c','d','e'}) == ('a','b','d','e')
    assert tx.select_actions({'a':.9,'b':.1}, {'c':3}, {'b','c'}) == ('b','c')
    checks.append('bounded deterministic selection excludes ineligible actions')
    cells = [[('a',1,.1,'same'),('b',2,.2,'x')], [('a',3,.1,'same'),('b',4,.3,'y')]]
    calls = []
    def evaluate(k): calls.append(k); return {'same':.6,'x':-.2,'y':.9}[k]
    staged = tx.stage_batch(cells,evaluate,lambda:None)
    assert staged==((1,.1,.6),(2,.2,-.2),(3,.1,.6),(4,.3,.9)) and calls==['same','x','y']
    checks.append('complete rectangular batch with duplicate-position score reuse')
    assert tx.stage_batch(cells,lambda key: None if key=='y' else .2,lambda:None) is None
    checks.append('last-cell incompleteness yields no transaction')
    class Cancelled(Exception):pass
    count=0
    def cancel():
        nonlocal count
        count+=1
        if count==4:raise Cancelled()
    try:tx.stage_batch(cells,evaluate,cancel)
    except Cancelled:pass
    else:raise AssertionError('Cancellation lost')
    checks.append('late cancellation yields no transaction')
    for bad in ([], [cells[0],cells[1][:1]], [cells[0],cells[0]],
                [[('a',1,float('nan'),'x')]], [cells[0]]*33):
        expect_error(lambda:tx.stage_batch(bad,evaluate,lambda:None))
    expect_error(lambda:tx.stage_batch(cells,lambda _:float('nan'),lambda:None))
    checks.append('coverage, duplicate, bound and nonfinite transaction guards')
    return checks


def native_contracts(seed):
    e, roots, children = engine(seed)
    before = fingerprint(e,roots)
    a,b = children[0][:2]
    old_a,old_b=e.node_leaf_value(a),e.node_leaf_value(b)
    valid=(a,old_a,-.7)
    invalid_batches=[[],[valid,valid],[valid,(b,99.,.7)], [valid,(999999,0.,.7)],
        [valid,(b,old_b,float('nan'))], [valid,(b,old_b,1.1)],
        [valid,(roots[0],e.node_leaf_value(roots[0]),.1)], [valid]*129]
    for batch in invalid_batches:
        expect_error(lambda:e.refresh_leaf_values_atomic(batch))
        assert fingerprint(e,roots)==before, 'Rejected transaction mutated native state'
    e.refresh_leaf_values_atomic([valid,(b,old_b,.7)])
    after=fingerprint(e,roots)
    assert after['infosets']==before['infosets'], 'Refresh reseeded learned regrets/statistics'
    for old,new in zip(before['nodes'],after['nodes'],strict=True):
        expected=dict(old)
        if old['id']==a:expected['value']=-.7
        if old['id']==b:expected['value']=.7
        assert new==expected
    expect_error(lambda:e.refresh_leaf_values_atomic([valid]))
    assert fingerprint(e,roots)==after
    # A separate terminal leaf must remain exact even if earlier cells are valid.
    r=e.add_root_from_fen('8/8/8/8/8/8/4k3/4K3 w - - 0 1')
    row=e.expand_node(r,True)
    terminal=next(c[3] for c in row if c[4])
    before_terminal=fingerprint(e,roots+[r])
    expect_error(lambda:e.refresh_leaf_values_atomic([(a,-.7,.2),
        (terminal,e.node_leaf_value(terminal),.5)]))
    assert fingerprint(e,roots+[r])==before_terminal
    for _ in range(32):e.equilibrium_pass_reach_weighted(roots,True,[1.]*len(roots))
    assert all(math.isfinite(x) for row in e.root_child_values(roots,True) for _,x in row)
    return dict(rejectedBatches=len(invalid_batches)+2,atomicCommit=True,
        sharedRegretsPreserved=True,terminalValuesPreserved=True,resolvedAgain=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True)
    p.add_argument('--stage',choices=('contracts','parity'),required=True)
    p.add_argument('--seeds',type=int,nargs='+',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();sys.path.insert(0,str(a.native.resolve()))
    if a.stage=='contracts':
        report=dict(passed=True,pure=pure_contracts(),native=native_contracts(a.seeds[0]))
    else:
        rows=[]
        for seed in a.seeds:
            e,roots,_=engine(seed);rows.append(dict(seed=seed,fingerprint=fingerprint(e,roots)))
        report=dict(passed=True,cases=rows)
    report.update(primitiveOnly=True,adapterWired=False,newGames=0,strengthEvidence=False)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')


if __name__=='__main__':main()
