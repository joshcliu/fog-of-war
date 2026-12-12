"""Mac wire adapter with explicit frozen runtime identity and opt-in reach."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]


def main():
    if sys.platform!='darwin':raise ValueError('Registered Mac adapter only')
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--reach',action='store_true');p.add_argument('--build',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True);p.add_argument('--identity',type=Path,required=True)
    p.add_argument('--identity-output',type=Path,required=True)
    args,rest=p.parse_known_args()
    runtime=json.loads(args.runtime.read_text());identity=json.loads(args.identity.read_text())
    if args.reach:
        native=args.build/'native';source=args.build/'source/src'
        sys.path[:0]=[str(native),str(source),str(ROOT)]
        pins=identity['hashes']
    else:
        source=ROOT/'.build/misty-macos-descendant-diagnostic-v1/source/src'
        sys.path[:0]=[str(source),str(ROOT)]
        pins=runtime['nativeModuleHashes']
    import fow_rust.fow_rust as native_module
    import fow_chess.cfr.gt_cfr as solver
    native_file=str(Path(native_module.__file__).resolve())
    source_file=str(Path(solver.__file__).resolve())
    native_hash=hashlib.sha256(Path(native_file).read_bytes()).hexdigest()
    source_hash=hashlib.sha256(Path(source_file).read_bytes()).hexdigest()
    assert native_file in pins and pins[native_file]==native_hash
    if args.reach:assert pins[source_file]==source_hash
    else:assert Path(source_file)==source/'fow_chess/cfr/gt_cfr.py'
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    import fow_bounded
    original=fow_bounded.EqProxy
    current={}
    methods=('equilibrium_pass_reach_weighted','equilibrium_pass_merged_weighted',
             'equilibrium_pass_merged','equilibrium_pass_weighted')
    class Observed(original):
        def __getattr__(self,name):
            method=super().__getattr__(name)
            if name not in methods:return method
            def call(*a,**kw):
                t=time.monotonic()
                try:return method(*a,**kw)
                finally:
                    elapsed=time.monotonic()-t
                    current['calls']+=1
                    current['reachCalls']+=int(name=='equilibrium_pass_reach_weighted')
                    current['maxCallSeconds']=max(current['maxCallSeconds'],elapsed)
            return call
    class Controller(Parent):
        def play(self,*a,**kw):
            current.clear();current.update(calls=0,reachCalls=0,maxCallSeconds=0.)
            move,row=super().play(*a,**kw)
            row['counterfactualReach']=dict(current,enabled=args.reach)
            return move,row
    def setup(sf):
        configure(sf,enabled=True)
        if args.reach:os.environ['FOW_EQ_CF_REACH']='1'
        else:assert 'FOW_EQ_CF_REACH' not in os.environ
        fow_bounded.EqProxy=Observed
    args.identity_output.write_text(json.dumps(dict(nativePath=native_file,nativeSha256=native_hash,
        solverPath=source_file,solverSha256=source_hash,enabled=args.reach,defaultChanged=False),indent=2)+'\n')
    adapter.Controller=Controller;adapter.configure=setup
    sys.argv=[adapter.__file__,*rest]
    with patch.object(Path,'read_text',portable_read):adapter.main()


if __name__=='__main__':main()
