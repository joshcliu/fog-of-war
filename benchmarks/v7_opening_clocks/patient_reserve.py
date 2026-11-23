"""Run the original clock treatment on fresh seats with confirmed between-turn suspension."""
import gzip
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import repertoire_isolation as patient
from benchmarks.v7_opening_clocks import isolated_bank_study as original
from benchmarks.v7_opening_clocks import bank_playing as bank


def test_stop():
    def sample(pid,state,ticks):
        return dict(pid=pid,state=state,cpuSeconds=ticks,rssBytes=90)
    asleep=[sample(1,"D",1),sample(2,"T",3)]
    stopped=[sample(1,"T",1),sample(2,"T",3)]
    changed=[sample(1,"T",1),sample(2,"T",4)]
    removed=[sample(1,"T",1)]
    cases=[("delayed",[asleep,stopped,stopped],True),
           ("cpu-change",[stopped,changed,changed],True),
           ("membership-change",[stopped,removed,removed],True),
           ("never-stopped",[asleep],False)]
    rows=[]
    for name,samples,should_finish in cases:
        now=[0.]
        calls=[]
        def failed_initial(group):
            group.frozen=True
            group.events.append(dict(controlError=dict(error="fixture timed out")))
            raise RuntimeError("Bot group did not stop")
        def take(_):
            row=samples[min(len(calls),len(samples)-1)]
            calls.append(row)
            return row
        def step(_):
            now[0]+=.5
        ctl=patient.PatientStops(SimpleNamespace(pid=1),"test",[])
        with patch.object(patient.ObservedStops,"freeze",failed_initial), patch.object(patient,"snapshot",take), \
             patch.object(patient.time,"monotonic",lambda:now[0]), patch.object(patient.time,"sleep",step):
            try:
                ctl.freeze()
                ok=True
            except RuntimeError as exc:
                assert "eight-second extension" in str(exc)
                ok=False
        assert ok==should_finish
        if ok:
            assert len(calls)==len(samples) and "extensionSeconds" in ctl.events[-1]
        else:
            assert ctl.events[-1]["unresolvedStop"] and now[0]>=8
        rows.append(dict(case=name,snapshotChecks=len(calls),accepted=ok))
    return rows


def main():
    path=Path(sys.argv[1]).resolve()
    plan=bank.read(path)
    previous=ROOT/plan["previousBuild"]
    def install(_,out,table):
        pinned=bank.read(previous/"build.json")
        assert bank.shared.sha(previous/"brain")==pinned["brain"]==plan["fixedBinary"]
        assert all(bank.shared.sha(previous/"sources"/name)==h for name,h in pinned["sources"].items())
        assert set(pinned["sources"])=={p.name for p in (previous/"sources").iterdir() if p.is_file()}
        shutil.copytree(previous/"sources",out/"sources")
        shutil.copy2(previous/"brain",out/"brain")
        bank.shared.save(out/"stop-recovery-contract.json",test_stop())
    validator=bank.audit_game
    def audit(p,dest,spec,table):
        row=validator(p,dest,spec,table)
        with gzip.open(dest/"isolation.json.gz","rt") as f:
            events=json.load(f)
        extensions=[e for e in events if "extensionSeconds" in e]
        assert len(extensions)==sum("controlError" in e for e in events)
        assert all(all(r["state"] in ("T","t","Z") for r in e["processes"]) for e in extensions)
        return dict(row,lateStops=len(extensions))
    with patch.object(original,"__file__",__file__),patch.object(original,"ObservedStops",patient.PatientStops), \
         patch.object(bank,"build",install),patch.object(bank,"audit_game",audit):
        original.main(path)


if __name__=="__main__":
    main()
