"""Seal the charged-clock experiment. Preserve the original, unplayed opening roster."""
from pathlib import Path
import hashlib,json
from benchmarks.v8_rc4_solver_updates.register import JOB as DRAFT, PLANS, ROOT

HERE=Path(__file__).resolve().parent
JOB="sketch5-v8-rc4-clock-refinement-2026-11-27-v1"
if __name__=="__main__":
    previous=PLANS/(DRAFT+".json")
    p=json.loads(previous.read_bytes())
    for file in (previous,*sorted(HERE.glob("*.py")),HERE/"refinement.inc"):
        p["hashes"][str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
    p.update(id=JOB,output="results/"+JOB,runner="benchmarks/v8_rc4_clock_refinement/study.py",
             supersedesUnlaunched=DRAFT,
             intervention="Only after ordinary RC4 completes its expansion, settlement and legal move on an unforced timed turn with at least two choices, re-solve the same tree for clamp((seconds to supervisor deadline - 20)/10, 0, 4) seconds. Use as many completed strategy updates as fit. A time check and previous pass duration govern admission; preserve a completed action throughout the extension. No node expansion or sampling during this phase. No minimum, maximum or quota of passes. 61000 is descriptive, the rounded historical median of v7; it never controls play. Both colors at 180+2 pay for this computation from the game clock. Use the same final policy draw to measure whether additional solving changes the action. Compare the original archived RC4 with this extension, both against submitted v7. All 400 field fixtures, seeds, paired rules and gates from the unlaunched design are identical.")
    with (PLANS/(JOB+".json")).open("x") as handle:
        json.dump(p,handle,indent=2)
        handle.write("\n")
