"""Extend the wall-clock interval shared by the v7 solver and expansion workers."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = ROOT / "results/sketch5-v7-fresh-root-grid-2026-11-23-v1"
MODE = "FOGITOS_FRESH_GROWTH"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def once(text, needle, replacement):
    if text.count(needle) != 1:
        raise ValueError(f"Unexpected source at {needle!r}")
    return text.replace(needle, replacement)


def build(out):
    src = out / "sources"
    shutil.copytree(PARENT / "sources", src)
    path = src / "search.hpp"
    assert sha(path) == json.loads((PARENT/"build.json").read_bytes())["search"]
    code = path.read_text()
    code = once(code, 'std::optional<bool> explorer={}) {',
                'std::optional<bool> explorer={}, uint64_t* published=nullptr) {')
    code = once(code, 'if(expand(node,evaluator)&&biased){', '''const bool added = expand(node,evaluator);
        if (added && published) ++*published;
        if (added && biased){''')
    anchor = 'double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;'
    code = once(code, anchor, (HERE/"window.inc").read_text())
    anchor = 'std::vector<std::thread> workers;'
    code = once(code, anchor, 'std::vector<uint64_t> extraNodes(evaluators.size(), 0);\n        ' + anchor)
    code = once(code, 'while(!stop&&now()<loop_end){', '''while(!stop){
                            const double admitted = now();
                            if (admitted >= workerEnd) break;
                            auto* counter = admitted >= ordinaryEnd ? &extraNodes[worker] : nullptr;''')
    code = once(code, 'expand_once(*engine,random,exploring);','expand_once(*engine,random,exploring,counter);')
    code = once(code, 'else expand_once(*engine,random);','else expand_once(*engine,random,{},counter);')
    anchor = '        m.set("mixedActions",'
    code = once(code, anchor, '''        m.text("growthMode",growthMode);
        m.set("growthGrant",grant);
        m.set("growthNodes",std::accumulate(extraNodes.begin(),extraNodes.end(),uint64_t(0)));
''' + (HERE.parent/"v7_fresh_grid/depth_metrics.inc").read_text() + anchor)
    path.write_text(code)
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"brain"],check=True)
    return {"brain":sha(out/"brain"),"search":sha(path),"parentSearch":sha(PARENT/"sources/search.hpp")}
