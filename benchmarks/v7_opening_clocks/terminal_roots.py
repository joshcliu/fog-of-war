"""Inspect the actual root mix after native v7 has chosen a move on a private replay."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_streamed_search.study import packets
from benchmarks.v7_opening_clocks import prepared_reply_study as base

ROOT = base.ROOT
DESIGN = Path(__file__).with_name("terminal_root_protocol.json")
PLAN = base.read(DESIGN)
OUT = ROOT / "results" / PLAN["id"]
STUDY = ROOT / "results" / PLAN["study"]
EXACT = STUDY / "terminal-private-belief-audit"


def build_probe():
    release = base.read(ROOT / "submission/selected/current.json")
    archive = ROOT / release["archive"]
    assert base.hash_file(archive) == PLAN["release"] == release["sha256"]
    source = OUT / "sources"
    source.mkdir()
    with ZipFile(archive) as package:
        for name in package.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (source / Path(name).name).write_bytes(package.read(name))
        for name in ("0.npz", "1.npz"):
            assert (base.MODEL / name).read_bytes() == package.read("model/" + name)
    old = ROOT / "results/local-v7-prepared-replies-2026-11-22-v1"
    pins = base.read(old / "build.json")
    assert pins["archive"] == PLAN["release"] and pins["stockfish"] == base.hash_file(base.ENGINE)
    pristine = old / "pristine"
    assert base.hash_file(pristine) == pins["pristine"]

    # Query the pre-existing private exposure audit only after the move is emitted.
    audit = (ROOT / "benchmarks/v6_threat_refresh/audit.inc").read_text()
    audit = replace(audit, "double mass=0;", "Vec prior(menu.size()); double prior_mass=0.; double mass=0;")
    audit = replace(audit, "mass+=w;++count;", "mass+=w;++count; prior_mass+=g.prior*g.chance[i];")
    audit = replace(audit, "weighted[a]+=w*loss;", "weighted[a]+=w*loss; prior[a]+=g.prior*g.chance[i]*loss;")
    audit = replace(audit, 'row.set("full",full[a]);', '''row.set("priorMass",prior[a]);
            row.set("rawStrategy",actual->rm.strategy[a]); row.set("regret",actual->rm.q[a]);
            row.set("full",full[a]);''')
    audit = replace(audit, 'result.set("reachMass",mass);', 'result.set("priorMass",prior_mass); result.set("reachMass",mass);')
    search = source / "search.hpp"
    anchor = "    void construct(const Pool& belief,Hist history) {"
    search.write_text(replace(search.read_text(), anchor, """
    bool loses_king(const State& board, Move move) const {
        auto after=::apply(board,move);
        return (after.pieces[5]&after.colors[!me]) && !survived(after,me);
    }
""" + audit + "\n" + anchor))
    brain = source / "brain.cpp"
    cpp = replace(brain.read_text(), "bool empty=false;", "size_t last_solved=0; bool empty=false;")
    cpp = replace(cpp, "            size_t seq,count;", """
            if(line.rfind("LABSUPPORT ",0)==0) {
                if(!bot || !last_solved || last_solved!=std::stoull(line.substr(11)))
                    throw std::logic_error("no completed private endpoint");
                std::cout<<bot->search->audit_private(bot->belief,bot->history).json()<<std::endl;
                continue;
            }
            last_solved=0;
            size_t seq,count;""")
    brain.write_text(replace(cpp, "choice=uci(result.first);m=std::move(result.second);",
                             "choice=uci(result.first);m=std::move(result.second);last_solved=seq;"))
    exe = OUT / "probe"
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", brain, "-o", exe], check=True)
    base.save(OUT / "build.json", dict(binary=base.hash_file(exe), released=PLAN["release"],
              stockfish=pins["stockfish"], models=pins["models"], pristine=pins["pristine"],
              protocol=base.hash_file(DESIGN), script=base.hash_file(Path(__file__)),
              sources={p.name: base.hash_file(p) for p in source.iterdir()}))
    return exe, pristine


def inspect(case):
    folder = STUDY / "match" / case
    exact = base.read(EXACT / (case+".json"))
    side = exact["side"]
    turns = {exact[tag]["turn"]: tag for tag in ("loss", "comparison")}
    seed, stream = packets(dict(folder=folder, side=side, turn=max(turns)))
    with gzip.open(folder / (side+".jsonl.gz"), "rt") as f:
        original = [json.loads(s) for s in f]
    inputs = [[previous, views, bank] for previous, views, bank, _ in stream]
    base.save(OUT / (case+"-private.json"), dict(seed=seed, side=side, turns=inputs))
    args = SimpleNamespace(brain=OUT/"probe", engine=base.ENGINE, rounds=0, seed=seed)
    actor = base.player.Worker(args, "candidate", side[0])
    result = {"id": case, "sourceReplay": base.hash_file(folder/"replay.json.gz"),
              "sourceTrace": base.hash_file(folder/(side+".jsonl.gz")), "decisions": []}
    try:
        for n, (previous, views, bank, menu) in enumerate(stream, 1):
            deadline = time.monotonic() + max(0.01, bank-min(2., bank*.25))
            actor.send(base.player.wire(n, previous, "-", bank, deadline, views))
            row = actor.read(deadline+10)
            assert row and row["seq"] == n and row["positions"] == original[n-1]["positions"]
            assert row["choice"] == "-" or row["choice"] in menu
            result["decisions"].append(row)
            if n not in turns:
                continue
            tag = turns[n]
            current = result[tag] = dict(available=row["choice"] != "-", reconstructed=row["choice"],
                                         recorded=exact[tag]["move"], turn=n)
            if not current["available"]:
                continue
            actor.send(f"LABSUPPORT {n}\n".encode())
            probe = actor.read(time.monotonic()+120)
            assert probe and probe["path"] == row["rootWorlds"] and probe["full"] == exact[tag]["pool"]
            assert set(probe["actions"]) == menu and all(
                a["full"] == exact[tag]["counts"][m] for m, a in probe["actions"].items())
            assert abs(sum(a["rawStrategy"] for a in probe["actions"].values())-1.) < 1e-5
            current["audit"] = probe
    finally:
        actor.close()
    base.save(OUT / (case+".json"), result)
    return result


def summarize(run, tag):
    item = run[tag]
    data = {k: v for k,v in item.items() if k != "audit"}
    if not item["available"]:
        return data
    audit = item["audit"]
    def metrics(move):
        a = audit["actions"][move]
        return {k: a[k]/audit[k] if audit[k] else None
                for k in ("full","distinct","path","priorMass","reachMass")} | {
                    "rawStrategy": a["rawStrategy"],
                    "weightedValue": a["utilityMass"]/audit["reachMass"] if audit["reachMass"] else None}
    safe = [m for m,a in audit["actions"].items() if a["full"] == 0]
    data.update(pool=audit["full"], paths=audit["path"], distinct=audit["distinct"], safe=len(safe),
                safeRawMass=sum(audit["actions"][m]["rawStrategy"] for m in safe),
                recordedRisk=metrics(item["recorded"]), reconstructedRisk=metrics(item["reconstructed"]))
    return data


def main():
    cases = sorted(p.stem for p in EXACT.glob("*-off.json") if base.read(p)["loss"]["safeMoves"])
    assert cases == PLAN["cases"]
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN, OUT/"protocol.json")
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    exe, pristine = build_probe()
    base.save(OUT/"parity.json", check_parity(exe, pristine, base.ENGINE))
    with ThreadPoolExecutor(max_workers=2) as lanes:
        runs = list(lanes.map(inspect, cases))
    base.save(OUT/"result.json", {r["id"]: {tag: summarize(r,tag) for tag in ("loss","comparison")} for r in runs})


if __name__ == "__main__":
    with base.compute_slot(PLAN["id"]):
        main()
