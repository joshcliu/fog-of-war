"""Explicit Mac wire for the frozen parent or default-off threat sampler."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
FLAGS=dict(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1',FOW_INFORMATION_COST='0')


def main():
    if sys.platform!='darwin':raise ValueError('Registered local Mac adapter only')
    p=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    p.add_argument('--threat-strata',action='store_true');p.add_argument('--study-plan',type=Path,required=True)
    p.add_argument('--identity-output',type=Path,required=True)
    a,rest=p.parse_known_args();plan=json.loads(a.study_plan.read_text())
    source=ROOT/plan['source'];native=ROOT/plan['native']
    sys.path[:0]=[str(native),str(source/'src'),str(ROOT)]
    import fow_rust.fow_rust as native_module
    import fow_chess.cfr.gt_cfr as solver
    import fow_chess.engine_v2 as engine_module
    actual=[Path(native_module.__file__).resolve(),Path(solver.__file__).resolve(),Path(engine_module.__file__).resolve()]
    assert actual[0].is_relative_to(native.resolve()) and all(p.is_relative_to(source.resolve()) for p in actual[1:])
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in actual}
    assert all(plan['hashes'][p]==h for p,h in hashes.items())
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_threat_strata.controller import Controller
    base=Controller if a.threat_strata else Parent
    class Audited(base):
        def __init__(self,*args,**kwargs):
            if a.threat_strata:kwargs['threat_strata']=True
            assert {k:os.environ.get(k) for k in FLAGS}==FLAGS
            super().__init__(*args,**kwargs)
        def play(self,*args,**kwargs):
            assert {k:os.environ.get(k) for k in FLAGS}==FLAGS
            move,row=super().play(*args,**kwargs)
            assert 'sample_root_fens' not in vars(self.enum)
            assert 'choose_move' not in vars(self.strategy._engine)
            row['threatSamplingConfiguration']=dict(enabled=a.threat_strata,runtimeFlags=dict(FLAGS))
            return move,row
    adapter.Controller=Audited
    def setup(sf):
        configure(sf,enabled=True)
        os.environ.update(FLAGS)
        a.identity_output.write_text(json.dumps(dict(threatStrata=a.threat_strata,hashes=hashes,
            runtimeFlags={k:os.environ.get(k) for k in FLAGS},defaultChanged=False),indent=2)+'\n')
    adapter.configure=setup
    sys.argv=[adapter.__file__,*rest]
    with patch.object(Path,'read_text',portable_read):adapter.main()


if __name__=='__main__':main()
