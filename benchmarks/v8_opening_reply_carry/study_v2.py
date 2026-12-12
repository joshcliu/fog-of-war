"""Keep a stable reference to the native parity check during harness injection."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_reply_carry import study

field,grid=study.field,study.grid
native_probe=field.jobs.probe


def probe(plan,dest,spec):
    with patch.object(field.jobs,"probe",native_probe):
        return study.probe(plan,dest,spec)


def main():
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan["id"]),patch.object(field.jobs,"execute",study.execute),
                  patch.object(field.jobs,"probe",probe),patch.multiple(grid,build=study.build,roster=study.roster,
                  summarize=study.summarize,__file__=__file__)):
                grid.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failure; fixture unplayed")
            study.audit_game(plan,Path(sys.argv[2]))


if __name__=="__main__": main()
