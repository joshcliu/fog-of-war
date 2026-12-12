"""Opt-in deep search/refinement composition; no belief or clock-policy changes."""
import argparse
from pathlib import Path
import os
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
REQUIRED=('--bounded','--king-guard','--deadline-contract','--coalesced-kluss',
          '--resolve-throughout','--idle-belief-budget')


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--deep-refinement',action='store_true')
    p.add_argument('--source',type=Path)
    p.add_argument('--local-portable',action='store_true')
    a,rest=p.parse_known_args()
    parent_path=ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not a.deep_refinement and not a.local_portable:
        os.execv(sys.executable,[sys.executable,str(parent_path),*rest])
    if not all(f in rest for f in REQUIRED):raise ValueError('Requires frozen idle-budget parent flags')
    if a.local_portable and sys.platform!='darwin':raise ValueError('Mac telemetry shim only')
    if a.deep_refinement:
        if a.source is None:raise ValueError('Missing isolated source overlay')
        from benchmarks.misty_deep_refinement.configuration import configure
        from benchmarks.misty_idle_budget.policy import Controller
        from benchmarks.misty_deadline_contract import adapter
        adapter.Controller=Controller
        adapter.configure=lambda sf:configure(sf,a.source,descendants=True,refinement=True)
        rest=[f for f in rest if f not in ('--idle-belief-budget','--resolve-throughout','--coalesced-kluss')]
    else:
        from benchmarks.misty_idle_budget import adapter
    sys.argv=[adapter.__file__,*rest]
    if a.local_portable:
        original=Path.read_text
        def read(path,*args,**kwargs):return '0' if str(path)=='/proc/self/statm' else original(path,*args,**kwargs)
        with patch.object(Path,'read_text',read):adapter.main()
    else:adapter.main()


if __name__=='__main__':main()
