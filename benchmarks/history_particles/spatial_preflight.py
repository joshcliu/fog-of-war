"""Input inventory and portable cached/full-model parity, before remote launch."""
import argparse,sys
from collections import Counter
from pathlib import Path
import numpy as np
import torch,chess
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.surrogate_data import select
from benchmarks.history_particles.contracts import record
from benchmarks.history_particles.review import FowBoard,position_key
from research.history_particles import Query
from research.history_bridge_surrogate import context,hypothesis
from research.history_spatial_surrogate import make_model,make_potential


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True,type=Path);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['preflightOutput'];out.mkdir(exist_ok=False)
    with compute_slot(plan['id']+' portable preflight'):
        assert {p:sha(ROOT/p) for p in plan['hashes']}==plan['hashes']
        torch.set_num_threads(1);torch.manual_seed(plan['contractSeed'])
        selection=select(ROOT,plan);save(out/'selection.json',selection);checks=[]
        actions=['e2e4','a7a6','e4e5','d7d5','e5d6','e7d6']
        for kind in ('additive','spatial'):
            model=make_model(kind).eval()
            for side in (True,False):
                query=Query.from_private(record(actions,side));cached=make_potential(query,model)
                board=FowBoard();keys=(position_key(board),);states=[]
                for depth in range(len(actions)):
                    states.append((board.fen(en_passant='fen',promoted=True),keys,depth))
                    board.push(chess.Move.from_uci(actions[depth]));keys=keys+(position_key(board),)
                values=np.array(cached.values(states));direct=[]
                for fen,k,d in states:
                    code,meta=hypothesis(fen,side,d,len(actions),Counter(k)[k[-1]])
                    with torch.inference_mode():
                        direct.append(float(model(torch.from_numpy(context(query,d)[None]),
                            torch.from_numpy(code[None]),torch.from_numpy(meta[None])).double().exp()[0]))
                error=float(np.max(abs(values-direct)));assert error<2e-6
                assert np.array_equal(values,cached.values(states))
                assert cached.value(board.fen(en_passant='fen',promoted=True),keys,len(actions))==1.
                assert np.all(values>0) and np.all(values<=1)
                checks.append(dict(kind=kind,side=side,maximumDiscrepancy=error,rows=len(states)))
        save(out/'review.json',dict(passed=True,inputOnlySelection=True,modelParity=checks,
            nativeExecution=False,training=False,selectedFamilies=len(selection['selected'])))
        print(dict(passed=True,families=len(selection['selected']),eligible=selection['eligibleFamilies']))


if __name__=='__main__':main()
