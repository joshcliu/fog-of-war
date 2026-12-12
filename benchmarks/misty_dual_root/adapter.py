"""Default-off root-game experiment on the frozen combined parent."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def readout(instances):
    return [dict(updates=g.updates, blendedUpdates=g.blended_updates,
        minimumResolveMass=g.minimum_resolve_mass, follow=g.follow_probs(),
        maxmargin=g.maxmargin_policy(), weights=g.world_weights()) for g in instances]


def main():
    p=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    p.add_argument('--dual-root-gadget',action='store_true');a,rest=p.parse_known_args()
    if a.dual_root_gadget:
        required=('--seed-once','--correctness-plan','--correctness-arm','--catastrophe-shortcircuit',
            '--bounded','--king-guard','--deadline-contract','--coalesced-kluss',
            '--resolve-throughout','--idle-belief-budget')
        if not all(f in rest for f in required):raise ValueError('Requires the complete combined parent')
        if rest[rest.index('--correctness-arm')+1:][:1]!=['combined']:raise ValueError('Combined arm required')
        from benchmarks.misty_catastrophe_shortcircuit import policy
        from benchmarks.misty_dual_root.gadget import root_rule
        parent=policy.Controller

        class Controller(parent):
            def play(self,*args,**kwargs):
                with root_rule('dual') as instances:
                    move,row=super().play(*args,**kwargs)
                row['dualRootGadget']=dict(enabled=True,rule='RM+ dual root blend; severity boost disabled',
                    gadgets=readout(instances))
                return move,row

        policy.Controller=Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv=[combined_adapter.__file__,*rest];combined_adapter.main()


if __name__=='__main__':main()
