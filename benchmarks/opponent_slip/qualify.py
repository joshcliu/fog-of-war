"""Enumerated-payoff check for strategic opponent regret, reach and value readout."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_counterfactual_repair.checks import Node, instantiate, policy, close


def oracle(native, enabled):
    cases = []
    for white in (False, True):
        for reverse in (False, True):
            roots = []
            for x, y in ((1., -.7), (-.4, .8)):
                leaf = lambda v: Node(value=v if white else -v)
                target = Node(white, 7, {3:leaf(x), 4:leaf(y)})
                responses = {1:target, 2:leaf(-.2)}
                root = Node(white, 1, {5:Node(not white, 8, responses), 6:leaf(.15)})
                if reverse:
                    responses[1], responses[2] = target, leaf(-.2)
                    root.children = dict(reversed(root.children.items()))
                    root.children[5].children = dict(reversed(responses.items()))
                roots.append(root)
            eng, ids, infos = instantiate(roots, 115300001)
            for i, (a,b,p) in {1:(5,6,.6),8:(1,2,.9),7:(3,4,.25)}.items():
                eng.seed_regret(i,a,p)
                eng.seed_regret(i,b,1-p)
            weights = [.23,.77]
            for turn in range(5):
                pi = policy(eng,infos)
                opp = (.875*pi[8][1]+.0625) if enabled else pi[8][1]
                vals = [pi[7][3]*x+pi[7][4]*y for x,y in ((1.,-.7),(-.4,.8))]
                turnv = [opp*v+(1-opp)*(-.2) for v in vals]
                got = eng.root_child_values(ids,white)
                for j, row in enumerate(got):
                    close(dict(row)[5],turnv[j]); close(dict(row)[6],.15)
                    close(eng.root_node_values([ids[j]],white)[0], pi[1][5]*turnv[j]+pi[1][6]*.15)
                expected = {}
                val = sum(w*v for w,v in zip(weights,turnv))
                ownbase = pi[1][5]*val+pi[1][6]*.15
                expected[1] = {5:val-ownbase,6:.15-ownbase}
                after = [sum(w*x for w,x in zip(weights,s)) for s in ((1.,-.4),(-.7,.8))]
                afterbase = pi[7][3]*after[0]+pi[7][4]*after[1]
                expected[7] = {3:opp*(after[0]-afterbase),4:opp*(after[1]-afterbase)}
                # Opponent's own model has no Resolve/root reweight in this pass.
                branches = [-sum(vals),.4]
                baseline = pi[8][1]*branches[0]+pi[8][2]*branches[1]
                scale = pi[1][5]*(.875 if enabled else 1.)
                expected[8] = {1:scale*(branches[0]-baseline),2:scale*(branches[1]-baseline)}
                eng.equilibrium_pass_reach_weighted(ids,white,weights)
                for info, arr in expected.items():
                    for key, value in arr.items():
                        close(eng.last_regret_get(info,key),value)
                cases.append([white,reverse,turn,turnv,pi])
    return cases


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("mode", choices=["parent","off","on"])
    p.add_argument("output", type=Path)
    args=p.parse_args()
    sys.path.insert(0, str(args.folder.resolve()))
    import fow_rust
    assert fow_rust.research_allocator() == "system"
    if args.mode=="on":
        fow_rust.EqEngine.enable_opponent_slip()
    result=oracle(fow_rust, args.mode=="on")
    n=fow_rust.EqEngine.opponent_slip_changed_sets() if args.mode!="parent" else 0
    assert bool(n)==(args.mode=="on")
    with args.output.open("x") as f:
        json.dump(dict(cases=result,changed=n), f)
