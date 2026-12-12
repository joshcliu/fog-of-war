"""Keep the representation panel independent if the separate width preflight holds."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_overnight_roots import study
field=study.field
frozen_width_winner=study.width_winner


def choose_width(p):
    job=Path(p["widthStudy"]).name
    remote=field.read(ROOT/"results/remote-jobs"/job/"state.json")
    if remote["status"]=="failed":
        field.save(ROOT/p["output"]/"width-on-hold.json",dict(job=job,reason="Independent width worker failed; no confirmation",worker=remote))
        return None,None
    if remote["status"]!="completed":
        raise RuntimeError("Width study requires a verified terminal receipt")
    return frozen_width_winner(p)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p["id"]),patch.object(study,"width_winner",choose_width):
                study.run(p,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/p["output"]/"startup-failures").iterdir()))>=p["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; fixture unplayed")
            study.game(p,Path(sys.argv[2]))
