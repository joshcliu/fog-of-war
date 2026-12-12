"""Post-decision inspection of a completed V6 search. Ordinary move selection is unchanged."""
from collections import deque
import json
import fcntl
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity, args_for

HERE = Path(__file__).parent


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    search = src / "search.hpp"
    needle = "    void construct(const Pool& belief,Hist history) {"
    search.write_text(replace(search.read_text(), needle, (HERE / "tree.inc").read_text() + "\n" + needle))
    brain = src / "brain.cpp"
    code = replace(brain.read_text(), "        bool empty=false;",
                   "        bool empty=false; size_t last_solved=0;")
    code = replace(code, "            size_t seq,count;", """            if(line.rfind("AUDIT ",0)==0){
                size_t seq;std::string action;std::istringstream in(line.substr(6));
                if(!(in>>seq>>action))throw std::runtime_error("bad audit request");
                Metrics receipt;receipt.flag("available",false);receipt.set("seq",seq);
                if(role=="candidate" && seq && seq==last_solved){
                    receipt=bot->search->exchange_audit(bot->history,action);
                    receipt.set("seq",seq);receipt.text("action",action);
                }
                std::cout<<receipt.json()<<std::endl;continue;
            }
            last_solved=0;
            size_t seq,count;""")
    code = replace(code, "choice=uci(result.first);m=std::move(result.second);",
                   "choice=uci(result.first);m=std::move(result.second);last_solved=seq;")
    brain.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-pthread", "-O3", str(brain), "-o", str(binary)], check=True)
    return binary


def audit(worker, seq, move):
    worker.send(f"AUDIT {seq} {move}\n".encode())
    r = worker.read(time.monotonic() + 60)
    assert r is not None and r["seq"] == seq
    return r


def validate(r, roots):
    assert r["available"] and r["rawTotals"][0] == roots and roots > 0
    assert r["rawTotals"][1] > 0 and r["rawTotals"][2] >= 0
    for k in range(3):
        has_mass = r["rawTotals"][k] > 0
        fields = [r["terminal"][k], r["expanded"][k], r["anySurvivingCapture"][k]]
        if has_mass:
            assert all(0 <= x <= 1+1e-8 for x in fields)
            assert fields[0] + fields[1] <= 1+1e-8
        else:
            assert all(x is None for x in fields)
        mass = 0
        for v in r["captures"].values():
            a, s, e, pol, value = [v[key][k] for key in ("available","safe","expanded","policyMass","conditionalValue")]
            if not has_mass:
                assert all(x is None for x in (a,s,e,pol,value))
                continue
            assert 0 <= s <= a+1e-8 and 0 <= pol <= e+1e-8 and e <= a+1e-8 and a <= 1+1e-8
            assert (value is None) == (e == 0)
            assert value is None or math.isfinite(value)
            mass += pol
        assert mass <= 1+1e-7


def qualify(binary, frozen, engine):
    parity = check_parity(binary, frozen, engine)
    worker = Worker(args_for(binary, engine), "candidate", "w")
    b = referee.FowBoard()
    try:
        first = [referee.observation(b, True)]
        assert not audit(worker, 1, "e2e4")["available"]
        worker.send(wire(1,"-","-",180,time.monotonic()+60,first))
        opening = worker.read(time.monotonic()+60)
        assert opening and opening["rootWorlds"] == 1
        first_tree = audit(worker, 1, "e2e4")
        validate(first_tree, 1)
        assert first_tree["captures"] == {}
        b.push_uci("e2e4")
        after = [referee.observation(b,True)]
        b.push_uci("d7d5")
        after.append(referee.observation(b, True))
        worker.send(wire(2,"e2e4","-",180,time.monotonic()+60,after))
        reply = worker.read(time.monotonic()+60)
        assert reply and reply["positions"] == 1 and reply["rootWorlds"] == 1
        assert not audit(worker, 1, "e2e4")["available"]
        result = audit(worker, 2, "e4d5")
        validate(result, 1)
        b.push_uci("e4d5")
        legitimate = {m.uci() for m in referee.fow_moves(b) if b.is_capture(m) and m.to_square == 35}
        assert result["captures"].keys() == legitimate and "d8d5" in legitimate
        assert result["captures"]["d8d5"]["available"][:2] == [1,1]
        assert result == audit(worker, 2, "e4d5")
        return dict(parity=parity, knownReply=result, first=first_tree, staleRejected=True)
    finally:
        worker.close()


def play_case(plan, case, dest):
    engine = ROOT / plan["stockfish"]
    args = args_for(ROOT / plan["output"] / "brain", engine)
    args.seed, args.rounds = case["seed"], 0
    # Each complete line contains only this seat's private views and actually played prior move.
    with (dest.parent/"engine-start.lock").open("a") as gate:
        fcntl.flock(gate,fcntl.LOCK_EX)
        worker = Worker(args, "candidate", case["side"][0])
    pending = deque()
    busy = None
    turns = []
    target = case["turns"][-1]["seq"]
    result = None
    try:
        for turn in case["turns"]:
            seq, bank = turn["seq"], turn["bank"]
            start = time.monotonic()
            hard = start + bank - min(2., .25*bank)
            pending.append((seq, wire(seq,turn["previous"],"-",bank,hard,turn["views"])))
            worker.resume()
            current = None
            while time.monotonic() < hard:
                if busy is None:
                    busy, packet = pending.popleft()
                    worker.send(packet)
                response = worker.read(hard)
                if response is None:
                    break
                assert response["seq"] == busy
                busy = None
                if response["seq"] == seq:
                    if time.monotonic() < hard:
                        current = response
                    break
            if busy is not None:
                worker.pause()
            turns.append(dict(seq=seq, choice=current["choice"] if current else None,
                              positions=current.get("positions") if current else None,
                              roots=current.get("rootWorlds") if current else None,
                              pending=len(pending)+int(busy is not None),
                              elapsed=time.monotonic()-start))
            if seq == target and current and current["choice"] != "-":
                result = audit(worker, seq, case["postSearchAuditAction"])
                validate(result, current["rootWorlds"])
                result["committedDistribution"] = current["strategy"]
                result["proposed"] = current["choice"]
                result["positions"] = current["positions"]
        report = dict(id=case["id"], side=case["side"], ownPly=case["ownPly"], turns=turns,
                      archivedAction=case["postSearchAuditAction"], archivedBoards=case["originalBoards"],
                      audit=result)
        shared.save(dest/"result.json",report)
        return report
    finally:
        worker.close()


def run(plan, path):
    assert state() == 1
    for name,pin in (plan["hashes"] | plan["remoteHashes"]).items():
        if shared.sha(ROOT/name) != pin:
            raise ValueError("Changed input: "+name)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    binary = build(ROOT/plan["base"],out)
    shared.save(out/"qualification.json",qualify(binary,ROOT/plan["reserveBrain"],ROOT/plan["stockfish"]))
    roster = json.loads((ROOT/plan["roster"]).read_bytes())
    cases = [pair[k] for pair in roster["pairs"] for k in ("loss","win")]
    assert len({c["id"] for c in cases}) == len(cases) == 16
    allocation = shared.hardware(plan["resources"],len(cases))
    lanes = shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    def action(case,lane):
        dest = out/case["id"]
        dest.mkdir()
        shared.save(dest/"private.json",case)
        status = shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=900)
        if status["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1600:])
        row=json.loads((dest/"result.json").read_bytes())
        return dict(id=case["id"],ok=True,ready=row["audit"] is not None,receipt=shared.sha(dest/"result.json"))
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
    rows = shared.schedule(cases,lanes,action,publish)
    if len(rows)!=len(cases) or not all(r["ok"] for r in rows):
        raise RuntimeError("Incomplete replay panel; inspect retained receipts")
    shared.save(out/"sealed.json",dict(rows=rows,binary=shared.sha(binary),fullGames=0))


if __name__ == "__main__":
    protocol = Path(sys.argv[1]).resolve()
    plan = json.loads(protocol.read_bytes())
    if len(sys.argv)==3:
        dest = Path(sys.argv[2])
        play_case(plan,json.loads((dest/"private.json").read_bytes()),dest)
    else:
        with compute_slot(plan["id"]):
            run(plan, protocol)
