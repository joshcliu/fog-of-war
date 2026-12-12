"""Run cache/gradient parity on the actual study host before real fitting."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.inventory_learning.budget_pipeline_contract import mechanics
from benchmarks.inventory_learning.budget_data import read,save

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);fixture=read(ROOT/plan['fixtureProtocol'])
    fixture=dict(fixture,contractSeed=plan['contractSeed'])
    result=mechanics(fixture)
    save(a.output,dict(result,contractSeed=plan['contractSeed'],device='cpu',originalTrainingFixturesOnly=True))
