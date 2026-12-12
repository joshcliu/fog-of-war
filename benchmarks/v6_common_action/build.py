"""Stage the opt-in information-set expansion scheduler on the frozen source."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace


def build(base, out):
    sources = out / "sources"
    shutil.copytree(base, sources)
    path = sources / "search.hpp"
    code = path.read_text()
    marker = "    void construct(const Pool& belief,Hist history) {"
    code = replace(code, marker, Path(__file__).with_name("pairs.inc").read_text() + "\n" + marker +
                   "\n        if(common_action) start_pair_index(ply(belief.states.at(0)));")
    code = replace(code, "            if(!threat_search)infos[node->info->identity]=node->info;",
                   "            index_parent(node);\n            if(!threat_search)infos[node->info->identity]=node->info;")
    code = replace(code, "node->expanding=false;expansions++;return true;",
                   "node->expanding=false;index_parent(node);expansions++;return true;")
    marker = "        NodePtr node;bool biased=false;"
    code = replace(code, marker, """        if(common_action && take_pair(evaluator)) return;
        Node* last_parent=nullptr;
        size_t last_action=0;
""" + marker)
    marker = "size_t action=draw(distribution,random);info.visit(action);node=node->children[action];"
    code = replace(code, marker, """size_t action=draw(distribution,random);info.visit(action);
                if(common_action){last_parent=node.get();last_action=action;}
                node=node->children[action];""")
    code = replace(code, "        if(expand(node,evaluator)&&biased){",
                   """        const bool published=expand(node,evaluator);
        if(common_action && published && last_parent){
            std::lock_guard<std::mutex> guard(mutex);
            offer_pair(last_parent,last_action);
        }
        if(published && biased){""")
    marker = '        m.set("recallEntries",recall.links.size());'
    code = replace(code, marker, marker + """
        m.flag("commonAction",common_action);
        m.set("pairedPublications",pair_published);m.set("pairedValueChanges",pair_changed);
        m.set("pairedBelowRoot",pair_below_root);m.set("pairedRaces",pair_lost_races);
        if(!witness.fields.empty())m.fields["pairWitness"]=witness.json();""")
    path.write_text(code)
    binary = out / "brain"
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", sources / "brain.cpp", "-o", binary], check=True)
    return binary
