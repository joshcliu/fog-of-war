"""Run the independently gated fitted-clock replication against two additional styles."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_validation.contracts import command_for
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import bank_playing as bank
from benchmarks.v7_opening_clocks import patient_reserve, recount_bank


def baseline_text():
    text=(ROOT/"vendor/mit-starter/baseline.py").read_text()
    text=replace(text,"import argparse","import argparse\nimport json\nimport os")
    text=replace(text,"    current = None",'    metrics = open(os.environ["OPENING_BASELINE_LOG"], "a", buffering=1)\n    current = None')
    text=replace(text,"            float(line)","            bank = float(line)")
    return replace(text,"        print('move '", '        print(json.dumps(dict(move=move.uci(),bank=bank,decisionSource="capture-baseline")),file=metrics)\n        print(\'move \'')


def canonical_aux(row):
    assert type(row["fallback"]) is bool and 0 <= row["clockAtPrompt"]
    assert "bank" not in row and "decisionSource" not in row and isinstance(row["move"],str)
    return dict(row,bank=row["clockAtPrompt"],decisionSource="fallback" if row["fallback"] else "search")


def check_primary(plan, primary_summary):
    name=plan["primaryStudy"]
    prior=ROOT/"results"/name
    result=bank.read(prior/"result.json")
    assert result["status"]=="complete"
    rows=[json.loads(l) for l in (prior/"match-closed.jsonl").read_text().splitlines()]
    assert len(rows)==288 and all(r["ok"] for r in rows)
    scores=primary_summary([r["row"] for r in rows])
    assert scores==result["scores"] and scores["advance"]
    independent={}
    def capture_audit(path, data):
        assert path==prior/"match-independent-audit.json"
        if path.exists():
            assert bank.read(path)==data
        independent.update(data)
    with patch.object(recount_bank,"save",capture_audit):
        recount_bank.check("match",name)
    assert independent["games"]==288 and not independent["forfeits"]
    return dict(plan=name, scores=bank.shared.sha(prior/"result.json"), games=len(rows), independent=independent)


def run():
    path=Path(sys.argv[1]).resolve()
    plan=bank.read(path)
    out=ROOT/plan["output"]
    original_launch=bank.launch_argv
    original_play=bank.play
    original_summary=bank.summarize
    def launch(p, spec, focal, seed, log):
        if focal or spec["opponent"]=="v7":
            return original_launch(p,spec,focal,seed,log)
        if spec["opponent"]=="auxiliary":
            return command_for(ROOT,p["auxiliarySpec"],{},seed,log)
        assert spec["opponent"]=="capture-baseline"
        return ["env","OPENING_BASELINE_LOG="+str(log),"PYTHONPATH="+str(ROOT/"vendor/mit-starter"),
                sys.executable,"-Bu",str(out/"capture-baseline.py"),"--seed",str(seed)]
    def play(p,dest,table):
        spec=bank.read(dest/"spec.json")
        if spec["opponent"]!="auxiliary":
            return original_play(p,dest,table)
        referee=bank.matches.referee
        raw_match=referee.run_match
        def preserve_and_alias(*args,**kwargs):
            game=raw_match(*args,**kwargs)
            side="black" if spec["color"]=="white" else "white"
            log=dest/(side+".jsonl")
            if log.exists():
                raw=log.read_bytes()
                with gzip.open(dest/(side+"-raw.jsonl.gz"),"xb") as f:
                    f.write(raw)
                with log.open("w") as f:
                    for line in raw.splitlines():
                        print(json.dumps(canonical_aux(json.loads(line))),file=f)
            return game
        with patch.object(referee,"run_match",preserve_and_alias):
            return original_play(p,dest,table)
    def summarize(rows):
        scores=original_summary(rows)
        scores["advance"] = scores["advance"] and scores["points"]["v7-reserve-clock"]>24
        return scores
    # Registration and the local contracts also exercise this instrumented starter.
    src=baseline_text()
    assert sha256(src.encode()).hexdigest()==plan["baselineWithMetrics"]
    def enter(target):
        if len(sys.argv)==2:
            admission=check_primary(plan, original_summary)
        else:
            admission=None
        def prepare(*args,**kwargs):
            # patient_reserve.main supplies the installer that checks each pinned source.
            result=installer(*args,**kwargs)
            (out/"capture-baseline.py").write_text(src)
            bank.shared.save(out/"primary-admission.json",admission)
            return result
        installer=bank.build
        with patch.object(bank,"build",prepare),patch.object(patient_reserve.original,"__file__",__file__):
            return original_entry(target)
    original_entry=patient_reserve.original.main
    with patch.object(bank,"launch_argv",launch),patch.object(bank,"play",play),patch.object(bank,"summarize",summarize), \
         patch.object(patient_reserve.original,"main",enter):
        patient_reserve.main()


if __name__=="__main__":
    run()
