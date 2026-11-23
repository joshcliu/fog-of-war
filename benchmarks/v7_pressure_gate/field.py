"""Run the locked privacy-aware policy against the same four opponent families."""
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_hidden_mobility import field
from benchmarks.v7_pressure_gate.build import build

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(plan["id"]), patch.object(field,"build",build), patch.object(field,"__file__",__file__):
            field.run(plan,path)
    elif sys.argv[2]=="--lane":
        with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        field.play(plan,Path(sys.argv[2]))
