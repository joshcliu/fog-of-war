"""Compose the archived six-ply forecast with the archived exchange correction."""
from pathlib import Path
import os
import shutil
import subprocess
from unittest.mock import patch

from benchmarks.paper_clock import study as shared
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import check_parity, history, args_for
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_king_horizon.contracts import verify as verify_horizon
import time

ROOT = Path(__file__).resolve().parents[2]
ARMS = {"control": (False, False), "exchange": (False, True),
        "horizon": (True, False), "combined": (True, True)}


def flags(arm):
    horizon, exchange = ARMS[arm]
    return {"FOW_KING_HORIZON": str(int(horizon)), "FOGITOS_EXCHANGE_VALUE": str(int(exchange))}


def build(plan, out):
    src = out / "sources"
    shutil.copytree(ROOT / plan["horizonParent"] / "sources", src)
    for name in ("exchange.hpp", "exchange_parameters.hpp"):
        shutil.copyfile(ROOT / plan["exchangeParent"] / "sources" / name, src / name)
    runtime = src / "runtime.hpp"
    code = replace(runtime.read_text(), '#include "evaluate.hpp"',
                   '#include "evaluate.hpp"\n#include "exchange.hpp"')
    code = replace(code, "    uint64_t horizon_calls=0;", '''    const bool exchange_enabled=[] {
        const char* option=std::getenv("FOGITOS_EXCHANGE_VALUE");
        return option && std::string(option)=="1";
    }();
    uint64_t exchange_changes=0;
    uint64_t horizon_calls=0;''')
    code = replace(code, "            if(before) {", '''            if(exchange_enabled) {
                double original=values[i];
                values[i]=exchange_value(children_[i],original);
                exchange_changes+=std::abs(values[i]-original)>1e-12;
            }
            if(before) {''')
    runtime.write_text(code)
    search = src / "search.hpp"
    code = replace(search.read_text(), "engine->horizon_calls=0;", "engine->exchange_changes=0;engine->horizon_calls=0;")
    code = replace(code, '        m.flag("kingHorizon"', '''        uint64_t exchange_count=0;
        for(auto& engine:evaluators)exchange_count+=engine->exchange_changes;
        m.flag("exchangeValue",evaluators.front()->exchange_enabled);
        m.set("exchangeChanges",exchange_count);
        m.flag("kingHorizon"''')
    search.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", binary], check=True)
    subprocess.run(["c++", "-std=c++17", "-O2", "-I", src, ROOT/"benchmarks/rc1_exchange_value/contracts.cpp",
                    "-o", out/"exchange-check"], check=True)
    return binary


def verify(row, focal, arm):
    horizon, exchange = ARMS[arm]
    verify_horizon(row, focal, focal and horizon)
    if focal:
        assert row["exchangeValue"] is exchange and row["exchangeChanges"] >= 0
        assert exchange or row["exchangeChanges"] == 0
    else:
        assert "exchangeChanges" not in row


def qualify(plan, out, binary):
    engine = ROOT / plan["stockfish"]
    refs = {"control": ROOT / plan["reserveBrain"], "horizon": ROOT / plan["horizonParent"] / "brain",
            "exchange": ROOT / plan["exchangeParent"] / "brain"}
    parity = {}
    for arm, ref in refs.items():
        with patch.dict(os.environ, flags(arm)):
            parity[arm] = check_parity(binary, ref, engine)
    turns = []
    for white in (True, False):
        with patch.dict(os.environ, flags("combined")):
            actor = Worker(args_for(binary, engine), "candidate", "w" if white else "b")
        try:
            for seq, (previous, views, legal) in enumerate(history(white), 1):
                end = time.monotonic() + 90
                actor.send(wire(seq, previous, "-", 180, end, views))
                row = actor.read(end)
                assert row["seq"] == seq and row["choice"] in legal
                verify(row, True, "combined")
                turns.append(dict(white=white, turn=seq, choice=row["choice"], horizon=row["horizonLeaves"],
                                  exchange=row["exchangeChanges"]))
        finally:
            actor.close()
    assert any(r["exchange"] and r["horizon"] for r in turns)
    return dict(parity=parity, combined=turns,
                exchangeContracts=subprocess.check_output([out/"exchange-check"],text=True).strip())
