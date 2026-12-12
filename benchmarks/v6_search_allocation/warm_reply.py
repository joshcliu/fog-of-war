"""Restore Stockfish's one-turn search history when cloning a post-reply seat."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace


def build(source: Path, dest: Path):
    src = dest/"sources"
    shutil.copytree(source, src)
    header = src/"runtime.hpp"
    code = replace(header.read_text(), "    std::string path,buffer;", """
    struct ReplyQuery {
        State state;
        int multipv;
        std::map<std::string,double> scores;
    };
    std::vector<ReplyQuery> reply_queries;
    bool recording_reply=false;
    bool restorable_reply=true;
    std::string path,buffer;""")
    code = replace(code, "            }return scores;", """
            }
            if(recording_reply && restorable_reply) {
                if(reply_queries.size()>=8192) restorable_reply=false;
                else reply_queries.push_back({state,multipv,scores});
            }
            return scores;""")
    code = replace(code, "// An interrupted UCI transaction", """
            if(recording_reply) restorable_reply=false;
            // An interrupted UCI transaction""")
    code = replace(code, "    uint64_t calls=0,castle_fallbacks=0;", """
    size_t record_reply(bool start_recording) {
        const auto count=reply_queries.size();
        if(start_recording && recording_reply) throw std::runtime_error("nested reply journal");
        reply_queries.clear();
        recording_reply=start_recording;
        restorable_reply=true;
        return count;
    }
    void restart_with_reply() {
        restart();
        if(!recording_reply) return;
        if(!restorable_reply) throw std::runtime_error("incomplete reply journal");
        recording_reply=false;
        const auto saved_calls=calls;
        const auto end=now()+30.;
        for(const auto& q:reply_queries) {
            if(analyse(q.state,q.multipv,end)!=q.scores)
                throw std::runtime_error("Stockfish reply replay changed a leaf evaluation");
        }
        calls=saved_calls;
        recording_reply=true;
    }
    uint64_t calls=0,castle_fallbacks=0;""")
    header.write_text(code)
    snapshot = src/"snapshot.hpp"
    snapshot.write_text(replace(snapshot.read_text(), "e->restart();", "e->restart_with_reply();"))
    main = src/"brain.cpp"
    marker = '            if(line.rfind("LABSNAP ",0)==0)'
    main.write_text(replace(main.read_text(), marker, """
            if(line=="LABREPLY START" || line=="LABREPLY END"){
                size_t queries=0;
                if(bot) for(auto& evaluator:bot->evaluators)
                    queries+=evaluator->record_reply(line=="LABREPLY START");
                std::cout<<"{\\"queries\\":"<<queries<<"}"<<std::endl;
                continue;
            }
""" + marker))
    binary = dest/"brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", main, "-o", binary], check=True)
    return binary
