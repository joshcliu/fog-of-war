"""Explicit fallback-family composition; delegates unchanged when disabled."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--early-king-guard',action='store_true')
    p.add_argument('--fallback-family',choices=('shield','captor'),required=True)
    a,rest=p.parse_known_args()
    parent_path=ROOT/('benchmarks/misty_king_shield/adapter.py' if a.fallback_family=='shield'
                     else 'benchmarks/misty_hidden_captor/adapter.py')
    if not a.early_king_guard:
        os.execv(sys.executable,[sys.executable,str(parent_path),*rest])
    required=('--idle-belief-budget','--resolve-throughout','--bounded','--king-guard',
              '--deadline-contract','--coalesced-kluss','--private-emergency','--king-shield')
    if not all(f in rest for f in required):raise ValueError('Incomplete frozen fallback flags')
    if ('--hidden-captor' in rest) != (a.fallback_family=='captor'):
        raise ValueError('Fallback family and flags disagree')
    if any(f in rest for f in ('--evidence-guard','--shadow-belief')):
        raise ValueError('Unregistered combination')
    from benchmarks.misty_early_guard.composition import controller_type
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    kwargs=dict(early_king_guard=True,king_shield=True,private_emergency=True)
    if a.fallback_family=='captor':kwargs['hidden_captor']=True
    base.Controller=partial(controller_type(a.fallback_family),**kwargs)
    removed=('--idle-belief-budget','--private-emergency','--king-shield','--hidden-captor')
    sys.argv=[parent.__file__,*[v for v in rest if v not in removed]]
    parent.main()


if __name__=='__main__':main()
