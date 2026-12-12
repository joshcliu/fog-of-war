"""Build the origin-disagreement treatment on the frozen fast-search source."""
import json
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_fresh_growth.build import once, sha, ROOT
from benchmarks.v7_reply_allocation.build import PARENT

HERE = Path(__file__).resolve().parent
FLAG = "FOGITOS_ORIGIN_SEARCH"
MODES = ("joint", "origin")


def build(out):
    src = out / "sources"
    shutil.copytree(PARENT / "sources", src)
    path = src / "search.hpp"
    parent_hash = sha(path)
    assert parent_hash == json.loads((PARENT / "build.json").read_bytes())["search"]
    code = path.read_text()
    anchor = "    bool terminal=false,fresh=true,expanding=false;"
    code = once(code, anchor, anchor + "\n    float initialScore=0.; // Same-horizon evaluation, immutable after publication.")
    anchor = "            Identity id{node->board.turn,node->histories[node->board.turn]};"
    code = once(code, anchor, "            for (auto& child:children) child->initialScore=child->value;\n" + anchor)
    anchor = "    void expand_once("
    code = once(code, anchor, (HERE / "origin.inc").read_text() + "\n" + anchor)
    anchor = "        std::vector<std::thread> workers;"
    code = once(code, anchor, """
        const char* selectedOrigin=std::getenv("FOGITOS_ORIGIN_SEARCH");
        const std::string originMode=selectedOrigin ? selectedOrigin : "joint";
        if (originMode!="origin" && originMode!="joint") throw std::runtime_error("Invalid origin mode");
        OriginWork origin;
        bool originStarted=false;
""" + anchor)
    anchor = "                            if(paper_v2){"
    code = once(code, anchor, """
                            if (worker==0 && counter && originMode=="origin" && !originStarted) {
                                originStarted=true;
                                const auto startOrigin=now();
                                verify_origin_moves(*engine,random,workerEnd,origin,*counter);
                                origin.elapsed=now()-startOrigin;
                                continue;
                            }
""" + anchor)
    anchor = '        m.text("growthMode",growthMode);'
    code = once(code, anchor, """
        m.text("originMode",originMode);
        m.flag("originStarted",originStarted); m.flag("originCompared",origin.compared);
        m.flag("originConflict",origin.conflict); m.set("originSeconds",origin.elapsed);
        m.text("originPolicyLeader",origin.policyLeader);
        for (int s=0;s<2;++s) {
            std::string label=s?"freshOrigin":"carryOrigin";
            m.text(label+"Move",origin.winner[s]); m.set(label+"Gap",origin.gap[s]);
            m.set(label+"Roots",origin.roots[s]); m.set(label+"Verified",origin.tested[s]);
            m.set(label+"Replies",origin.replies[s]); m.set(label+"Answers",origin.answers[s]);
        }
""" + anchor)
    path.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", src/"brain.cpp", "-o", out/"brain"], check=True)
    return dict(brain=sha(out/"brain"), search=sha(path), parentSearch=parent_hash)
