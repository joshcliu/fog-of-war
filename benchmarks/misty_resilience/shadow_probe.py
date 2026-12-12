"""Does an independent cursor retain witnesses for known exhausted histories?"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,required=True)
    p.add_argument('--cases',type=Path,required=True)
    a=p.parse_args()
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_resilience.shadow import ShadowBelief
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from referee import FowBoard,observation
    rows=[]
    for index,case in enumerate(json.loads(a.cases.read_text())):
        wire,own=private_fixture(ROOT/case['replay'],case['color'])
        side=case['color']=='white';history=PrivateHistory(side)
        ledger=LedgerEnumerator(side,a.seed+index);shadow=ShadowBelief(side,a.seed+index)
        turns=[]
        for ply in range(case['ply']+1):
            obs=history.accept(wire[ply])
            if ply:
                if (ply%2==1)==side:ledger.update_own_move(chess.Move.from_uci(own[ply-1]),obs)
                else:ledger.update_opp_move(obs)
            if (ply%2==0)!=side:continue
            start=time.monotonic();row=shadow.advance(ledger,start+.100)
            assert time.monotonic()-start<=.150
            if row['ready']:
                fens=shadow.ledger.native.get_by_index(list(range(min(32,shadow.ledger.size))))
                assert all(observation(FowBoard(f),side)==wire[ply] for f in fens)
            turns.append(dict(ply=ply,**row))
        rows.append(dict(case=case,turns=turns,supportedAtTarget=turns[-1]['ready']))
    print(json.dumps(dict(integrityPassed=True,cases=rows,
        targetWitnesses=sum(r['supportedAtTarget'] for r in rows),strengthEvidence=False,
        limitation='Fixed recorded own actions, separate Mac runtime; not reproduction of the Linux main cursor or a counterfactual win.')),flush=True)


if __name__=='__main__':main()
