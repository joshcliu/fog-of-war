"""Verify both the ordinary Linux launch and the repaired source pin, keeping any stderr on failure."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger import balanced_preflight as wire
from benchmarks.private_danger.build_balanced_rc2 import build, OUT, NAME


def qualify():
    report=wire.check()
    report["originalContractArchive"]=report["archiveSha256"]
    report["archiveSha256"]=build()
    return report


if __name__=="__main__":
    from unittest.mock import patch
    plan=wire.read(Path(sys.argv[1]))
    directory=ROOT/"results"/(plan["id"]+"-preflight")
    original=wire.check
    def repaired_check():
        with patch.object(wire,"check", original):
            return qualify()
    with compute_slot("test repaired king-root policy over the production wire"):
        with patch.object(wire,"check",repaired_check), patch.object(wire,"OUT",OUT), patch.object(wire,"NAME",NAME):
            try:
                wire.preflight(plan)
            except Exception as exc:
                if directory.is_dir():
                    wire.save(directory/"failure.json",dict(error=str(exc),stderr=str(getattr(exc,"private_diagnostics",""))[-3000:]))
                raise
