"""Instrument the submitted expansion walk and add an opt-in same-history redirect."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE=Path(__file__).parent

def build(base,out):
    dest=out/"sources"
    shutil.copytree(base,dest)
    path=dest/"search.hpp"
    src=replace(path.read_text(),"class Search {",(HERE/"walk.hpp").read_text()+"\nclass Search {")
    src=replace(src,"std::optional<bool> explorer={}) {","std::optional<bool> explorer={}, WalkLog* log=nullptr, bool retry=false) {")
    src=replace(src,"NodePtr node;bool biased=false;",'''NodePtr node;bool biased=false,redirected=false;
        NodePtr first,last;size_t first_action=0,last_action=0;
        bool sampled=log && (++log->attempts%64==1);
        bool track=retry && log && ((log->streak+1)%8==0);
        double started=sampled?now():0., locked=0.;''')
    src=replace(src,"            auto attempt=step++;",'''            if(sampled){
                locked=now();++log->sampled;log->wait_seconds+=locked-started;
            }
            bool fresh_block=false;
            auto attempt=step++;''')
    src=replace(src,"if(node->fresh)return;","if(node->fresh){fresh_block=true;break;}")
    src=replace(src,"size_t action=draw(distribution,random);info.visit(action);node=node->children[action];",'''
                size_t action=draw(distribution,random);
                if(track && info.player==exploring){
                    if(!first){first=node;first_action=action;}
                    last=node;last_action=action;
                }
                info.visit(action);node=node->children[action];''')
    src=replace(src,"            if(node->terminal||node->expanding)return;",'''
            bool blocked=fresh_block || node->terminal || node->expanding;
            if(sampled){
                double duration=now()-locked;
                log->selection_seconds+=duration;
                if(blocked){++log->sampled_blocks;log->blocked_seconds+=duration;}
            }
            if(blocked){
                if(!log)return;
                if(fresh_block)++log->fresh;
                else if(node->terminal)++log->terminal;
                else ++log->busy;
                ++log->streak;
                if(!retry || log->streak%8!=0)return;
                auto other=sibling_leaf(last,last_action);
                if(!other && first!=last)other=sibling_leaf(first,first_action);
                if(!other)return;
                ++log->offered;redirected=true;node=std::move(other);
            }''')
    src=replace(src,"        if(expand(node,evaluator)&&biased){",'''        bool published=expand(node,evaluator);
        if(log){
            if(published){log->streak=0;if(redirected)++log->redirected;else ++log->ordinary;}
            else if(!redirected){++log->race;++log->streak;}
        }
        if(published&&biased){''')
    src=replace(src,"        std::vector<std::thread> workers;",'''
        const char* arm=std::getenv("FOW_BLOCKED_WALKS");
        bool retry=arm && std::string(arm)=="redirect";
        bool audit=retry || (arm && std::string(arm)=="measure");
        std::vector<WalkLog> walk_logs(evaluators.size());
        std::vector<std::thread> workers;''')
    src=replace(src,"expand_once(*engine,random,exploring);","expand_once(*engine,random,exploring,audit?&walk_logs[worker]:nullptr,retry);")
    src=replace(src,'        m.set("constructionSeconds",',(HERE/"telemetry.inc").read_text()+'\n        m.set("constructionSeconds",')
    path.write_text(src)
    brain=dest/"brain.cpp"
    src=replace(brain.read_text(),"int rounds=prefix?4:opt.rounds;",'''int rounds=prefix?4:opt.rounds;
                        if(const char* target=std::getenv("FOW_WALK_TARGET")){
                            if(seq<size_t(std::stoull(target)))rounds=24;
                        }''')
    brain.write_text(src)
    exe=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",brain,"-o",exe],check=True)
    contract=out/"walk-contract"
    subprocess.run(["c++","-std=c++17","-O2","-pthread","-I",dest,HERE/"contract.cpp","-o",contract],check=True)
    subprocess.run([contract],check=True)
    return exe
