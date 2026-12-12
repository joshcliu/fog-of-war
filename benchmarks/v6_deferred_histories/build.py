"""Stage deferred perfect recall in an opt-in copy of the release."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(source, out):
    target = out / "sources"
    shutil.copytree(source, target)
    header = target / "search.hpp"
    body = header.read_text()
    body = replace(body, "    std::array<Hist,2> histories{};",
                   "    std::array<Hist,2> histories{};\n    Move deferred_move{-1,-1};")
    body = replace(body, "    bool paper_v2=false;", """    bool paper_v2=false;
    const bool defer_histories=std::getenv("FOW_DEFER_HISTORIES")!=nullptr;
    const bool audit_histories=std::getenv("FOW_TREE_HISTORY_AUDIT")!=nullptr;
    uint64_t edges_deferred=0, edges_materialized=0;

    // Only search code holding the tree lock, or construction before workers start,
    // can publish an information-set identity. An unexpanded edge keeps its parents alive.
    void finish_history(const NodePtr& node) {
        if(node->deferred_move.from<0) return;
        auto ids=node->histories;
        bool mover=!node->board.turn;
        ids[mover]=recall.append(ids[mover],"a:"+uci(node->deferred_move));
        for(bool side:{false,true})
            ids[side]=recall.append(ids[side],"o:"+observation(node->board,side));
        node->histories=ids;
        node->deferred_move.from=-1;
        ++edges_materialized;
    }
""" + (HERE/"audit.inc").read_text())
    body = replace(body, "            node->expanding=true;", "            finish_history(node);\n            node->expanding=true;")
    old = """                    histories[node->board.turn]=recall.append(histories[node->board.turn],"a:"+uci(move));
                    for(bool side:{false,true})histories[side]=recall.append(histories[side],"o:"+observation(board,side));
                    children.push_back(leaf(board,histories,node->trail));boards.push_back(board);"""
    new = """                    if(!defer_histories){
                        histories[node->board.turn]=recall.append(histories[node->board.turn],"a:"+uci(move));
                        for(bool side:{false,true})histories[side]=recall.append(histories[side],"o:"+observation(board,side));
                    }
                    children.push_back(leaf(board,histories,node->trail));boards.push_back(board);
                    if(defer_histories){ children.back()->deferred_move=move; ++edges_deferred; }"""
    body = replace(body, old,new)
    body = replace(body,"                    Root r(node);r.counter_reach", "                    finish_history(node);\n                    Root r(node);r.counter_reach")
    body = replace(body, '        m.fields["strategy"]=strategy.json();return',
                   '''        if(defer_histories){m.set("edgesDeferred",edges_deferred);m.set("edgesMaterialized",edges_materialized);}
        if(audit_histories) m.text("treeHistoryReceipt",history_tree_receipt());
        m.fields["strategy"]=strategy.json();return''')
    header.write_text(body)
    exe = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", str(target/"brain.cpp"), "-o", str(exe)], check=True)
    return exe
