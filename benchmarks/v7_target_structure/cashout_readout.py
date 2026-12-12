"""Exercise the private continuation evaluator on early v7 search trees, without game labels."""
from collections import Counter, defaultdict
import gzip
import json
import math
from pathlib import Path

from benchmarks.v7_fixed_opponent import linked_study
from benchmarks.v7_target_structure import private_cashout as cash


def score(raw, arm, actor):
    ref=cash.ref
    branches=defaultdict(float)
    expanded=0.
    for r in raw['rows']:
        if r['arm']!=arm:
            continue
        assert math.isclose(sum(r['policy']),1.,abs_tol=1e-7)
        expanded+=r['mass']
        for action,prob in zip(r['actions'],r['policy'],strict=True):
            if prob*r['mass']>0.:
                branches[r['fen'],action]+=prob*r['mass']
    cases=[]
    skipped=Counter()
    for (fen,action),w in branches.items():
        b=ref.FowBoard(fen)
        assert b.turn!=actor
        sight=ref.observation(b,actor)
        move=b.parse_uci(action)
        if b.halfmove_clock and not b.is_zeroing(move):
            # These FEN exports omit the pre-setup repetition ledger.
            skipped['earlier repetition possible']+=w
            continue
        debt=cash.material_gain(b,move)
        b.push(move)
        # One or both of the last two plies was a capture or pawn move.
        counts=Counter([ref.position_key(b)])
        if ref.outcome(b,counts) is not None:
            skipped['terminal']+=w
            continue
        cases.append(cash.Continuation(w,sight,b,counts,-debt))
    covered=sum(c.weight for c in cases)
    assert abs(expanded-covered-sum(skipped.values()))<1e-7 and expanded<1.+1e-6
    shared,oracle,policy=cash.continuation_value(cases) if cases else (0.,0.,{})
    return dict(expandedMass=expanded,coveredMass=covered,skipped=skipped,worldReplyPairs=len(cases),
                privateDecisions=len(policy),privateCaptures=sum(v is not None for v in policy.values()),
                sharedMaterialOnCoveredMass=shared,oracleMaterialOnCoveredMass=oracle)


def run():
    protocol=linked_study.read(linked_study.PLAN)
    cases=protocol['cases'][:4]  # First two complete families, by prespecified parent order.
    assert len({c['block'] for c in cases})==2 and [c['side'] for c in cases]==[0,1,0,1]
    rows=[]
    for case in cases:
        n=case['index']
        receipt=linked_study.OUT/f'decision-{n}.json'
        r=linked_study.read(receipt)
        assert r['index']==n and r['side']==case['side']
        row=dict(index=n,side=r['side'],moves=r['moves'],receipt=linked_study.native.digest(receipt))
        if r['status']=='priced':
            graph=linked_study.OUT/f'readout-{n}.json.gz'
            assert linked_study.native.digest(graph)==r['tree']
            with gzip.open(graph,'rt') as f:
                raw=json.load(f)
            row.update(tree=r['tree'],arms=[score(raw,a,r['side']==0) for a in (0,1)])
        rows.append(row)
    dest=linked_study.ROOT/'results/local-v7-private-cashout-readouts-2026-11-27-v1.json'
    linked_study.write(dest,dict(parent=linked_study.native.digest(linked_study.PLAN),
        source=linked_study.native.digest(Path(__file__)),evaluator=linked_study.native.digest(Path(cash.__file__)),
        interpretation='Engineering readout on the first two paired opening families of the archived private-tree study, after its choices were sealed individually. No outcome labels read. Use the native reply distribution and only expanded replies with known repetition status. Values condition on covered mass, start immediately after our hypothetical setup and include the cost of the opponent reply. Hypothetical worlds yielding the same own observation pair share a follow-up move. This measures available tactical exchanges, not complete-game value or strength.',rows=rows))
    print([(r['index'],[(round(a['coveredMass'],3),round(a['sharedMaterialOnCoveredMass'],3),
                         round(a['oracleMaterialOnCoveredMass'],3)) for a in r.get('arms',[])]) for r in rows])


if __name__=='__main__':
    run()
