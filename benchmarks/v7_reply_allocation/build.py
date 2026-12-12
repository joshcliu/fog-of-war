"""Build an opt-in reply allocator on the archived joint expansion source."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_fresh_growth.build import once, sha, ROOT

HERE = Path(__file__).resolve().parent
PARENT = ROOT / "results/sketch5-v7-fresh128-growth-150-2026-11-23-v1"
FLAG = "FOGITOS_REPLY_ALLOCATION"
MODES = ("joint", "blind", "disagreement")


def build(out):
    src = out / "sources"
    shutil.copytree(PARENT / "sources", src)
    path = src / "search.hpp"
    parent_hash = sha(path)
    code = path.read_text()
    anchor = "    void expand_once("
    code = once(code, anchor, (HERE / "allocation.inc").read_text() + "\n" + anchor)
    anchor = "        std::vector<std::thread> workers;"
    code = once(code, anchor, """
        const char* rawAllocation = std::getenv("FOGITOS_REPLY_ALLOCATION");
        const std::string allocationMode = rawAllocation ? rawAllocation : "joint";
        if (allocationMode!="joint" && allocationMode!="blind" && allocationMode!="disagreement")
            throw std::runtime_error("Unknown reply allocation mode");
        ReplyAllocation allocationStats;
        bool allocationStarted=false;
""" + anchor)
    anchor = "                            if(paper_v2){"
    code = once(code, anchor, """
                            if (worker==0 && counter && allocationMode!="joint" && !allocationStarted) {
                                allocationStarted=true;
                                allocate_replies(*engine,random,workerEnd,allocationMode=="disagreement",
                                                 allocationStats,*counter);
                                continue;
                            }
""" + anchor)
    anchor = '        m.text("growthMode",growthMode);'
    code = once(code, anchor, """
        m.text("replyAllocation",allocationMode);
        m.flag("allocationStarted",allocationStarted);
        m.text("allocationFirst",allocationStats.initialTop);
        m.set("allocationPanels",allocationStats.panels);
        m.set("allocationComparable",allocationStats.comparable);
        m.set("allocationDiffering",allocationStats.differing);
        m.set("allocationSelected",allocationStats.selected);
        m.set("allocationSelectedDiffering",allocationStats.selectedDiffering);
        m.set("allocationProbes",allocationStats.probeNodes);
        m.set("allocationFollows",allocationStats.followNodes);
""" + anchor)
    path.write_text(code)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return dict(brain=sha(out/"brain"),parentSearch=parent_hash,search=sha(path))
