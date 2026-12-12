"""Freeze the native v7 lab parent and expose the candidate only to its own private worker."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v8_black_defense import study as parent

HERE = Path(__file__).resolve().parent


def build(plan, out):
    src = out / "sources"
    shutil.copytree(parent.ROOT/plan["baseLaboratory"]/"sources", src)
    shutil.copyfile(HERE/"planner.hpp", src/"exchange_plan.hpp")
    brain = src/"brain.cpp"
    code = replace(brain.read_text(), '#include "black_defense.hpp"', '#include "black_defense.hpp"\n#include "exchange_plan.hpp"')
    marker = '            if(line=="LABACTUAL"){'
    code = replace(code, marker, '''
            if(line.rfind("LABEXCHANGE ",0)==0 && bot && !side && !empty){
                std::istringstream request(line.substr(12));std::string move;uint64_t seed;double seconds;
                if(!(request>>move>>seed>>seconds) || seconds<=0 || seconds>2)
                    throw std::runtime_error("bad exchange plan request");
                std::cout<<exchange_plan::prepare(*bot,move,seed,opt.engine,seconds).json()<<std::endl;
                continue;
            }
            if(line=="LABEXCHANGEMENU" && bot && !side){
                Metrics menu;
                if(!empty && bot->search->actual && bot->search->actual->identity==Identity{false,bot->history}){
                    for(auto m:bot->search->actual->actions)menu.flag(uci(m),true);
                }
                std::cout<<menu.json()<<std::endl;continue;
            }
''' + marker)
    brain.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", str(brain), "-o", str(out/"brain")], check=True)
    parent.shared.save(out/"build.json", dict(binary=parent.shared.sha(out/"brain"),
                                              sources={f.name:parent.shared.sha(f) for f in src.iterdir()}))


def eligible(view, move):
    chess = parent.live.referee.chess
    m = chess.Move.from_uci(move)
    return view[m.from_square] in "nbrq" and view[m.to_square] in "NBRQ"


def lookup(table, views, native, menu):
    entry = table.get("entries", {}).get("".join(views))
    if entry is None:
        return native, "unseen private reply"
    if not menu or native not in menu or set(menu) != set(entry["scores"]):
        return native, "current menu unavailable or changed"
    best = entry["move"]
    if best == native:
        return native, "agreement"
    if entry["scores"][best]-entry["scores"][native] < .02:
        return native, "small margin"
    return best, "changed"
