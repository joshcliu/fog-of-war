"""Add targeted opposite-world expansion to an isolated copy of the parent search."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.paper_clock.study import sha,save


def build(parent,out):
    src=out/'sources';src.mkdir()
    for name,digest in json.loads((parent/'build.json').read_text())['sources'].items():
        assert sha(parent/'sources'/name)==digest
        shutil.copyfile(parent/'sources'/name,src/name)
    path=src/'search.hpp'
    code=replace(path.read_text(),'    bool king_sampling=false;', '''    bool paired_replies=false;
    size_t partner_attempts=0,partner_lookups=0,partner_selected=0,partner_expanded=0;
    double partner_seconds=0.;
#include "partners.inc"
    bool king_sampling=false;''')
    code=replace(code,'NodePtr node;bool biased=false;', 'NodePtr node;bool biased=false,paired=false;')
    anchor='            while(!node->children.empty()){'
    code=replace(code,anchor,'''            bool first=true;
            const bool seek=paired_replies && exploring!=me && ++partner_attempts%4==0;
'''+anchor)
    anchor='size_t action=draw(distribution,random);info.visit(action);node=node->children[action];'
    code=replace(code,anchor,anchor+'''
                if(first && seek && !node->children.empty()){
                    auto started=now();++partner_lookups;
                    auto partner=missing_reply_world(g,node,me);
                    partner_seconds+=now()-started;
                    if(partner){node=std::move(partner);paired=true;++partner_selected;break;}
                }
                first=false;''')
    code=replace(code,'        if(expand(node,evaluator)&&biased){','''        bool expanded=expand(node,evaluator);
        if(paired && expanded){std::lock_guard<std::mutex> guard(mutex);++partner_expanded;}
        if(expanded&&biased){''')
    anchor='        hard_deadline=deadline;double start=now();'
    code=replace(code,anchor,'''        partner_attempts=partner_lookups=partner_selected=partner_expanded=0;partner_seconds=0.;
'''+anchor)
    anchor='        if(king_sampling)m.text("rootSampling","king");'
    code=replace(code,anchor,'''        if(paired_replies){
            m.set("partnerAttempts",partner_attempts);m.set("partnerLookups",partner_lookups);
            m.set("partnerSelected",partner_selected);m.set("partnerExpanded",partner_expanded);
            m.set("partnerSeconds",partner_seconds);
        }
'''+anchor)
    path.write_text(code)
    path=src/'brain.cpp'
    code=replace(path.read_text(),'        bool empty=false;','''        const char* pair_flag=std::getenv("FOGITOS_PAIRED_REPLIES");
        const bool paired_replies=pair_flag && std::string(pair_flag)=="1";
        bool empty=false;''')
    anchor='                        int rounds=prefix?4:opt.rounds;'
    path.write_text(replace(code,anchor,'                        bot->search->paired_replies=paired_replies;\n'+anchor))
    for name in ('partners.inc','contracts.cpp'):
        shutil.copyfile(HERE/name,src/('paired_contracts.cpp' if name=='contracts.cpp' else name))
    for code,binary in [('paired_contracts.cpp','contracts'),('brain.cpp','brain')]:
        subprocess.run(['c++','-O3','-std=c++17','-pthread',src/code,'-o',out/binary],check=True)
    subprocess.run([out/'contracts'],check=True)
    save(out/'build.json',dict(binary=sha(out/'brain'),sources={f.name:sha(f) for f in src.iterdir()}))
