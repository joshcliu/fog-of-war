"""Explicit fixed material budget on the unchanged combined-correctness base."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    p.add_argument('--fixed-material-budget',action='store_true');a,rest=p.parse_known_args()
    if a.fixed_material_budget:
        required=('--seed-once','--correctness-plan','--correctness-arm',
                  '--catastrophe-shortcircuit','--bounded','--king-guard',
                  '--deadline-contract','--coalesced-kluss',
                  '--resolve-throughout','--idle-belief-budget')
        if not all(f in rest for f in required):raise ValueError('Requires the complete frozen parent')
        if rest[rest.index('--correctness-arm')+1:][:1]!=['combined']:
            raise ValueError('Requires combined correctness')
        from benchmarks.misty_catastrophe_shortcircuit import policy
        from benchmarks.misty_fixed_material.policy import configure_engine
        parent=policy.Controller

        class Controller(parent):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                configure_engine(self.strategy._engine,True)

            def play(self,*args,**kwargs):
                move,row=super().play(*args,**kwargs)
                row['fixedMaterialBudget']=dict(enabled=True,baseCp=12,maxSupportMultiplier=1)
                return move,row

        policy.Controller=Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv=[combined_adapter.__file__,*rest];combined_adapter.main()


if __name__=='__main__':main()
