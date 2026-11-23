"""Stage an opt-in worker from the released sources. The default keeps native sampling and scoring."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    shutil.copyfile(HERE / "prefetch.hpp", src / "prefetch.hpp")
    belief = src / "belief.cpp"
    code = belief.read_text()
    hook = """struct BoardStream {
        virtual ~BoardStream() = default;
        virtual void accepted(const State&)=0;
        virtual void count(size_t)=0;
        virtual void entry(size_t,const State&)=0;
    };
    static thread_local BoardStream* current_stream=nullptr;
    static thread_local bool split_update=false;
    """
    code = "#include <future>\n" + replace(code, 'extern "C" {', hook + 'extern "C" {')
    begin = code.index("        auto add=")
    middle = code.index("            if(sampling)", begin)
    close = code.index("        };", middle)
    store = "        auto store=[&](const State& child){\n            if(current_stream) current_stream->accepted(child);\n" + code[middle:close] + "        };\n"
    code = code[:begin] + store + code[begin:middle] + "            store(child);\n" + code[close:]
    start = code.index("        for(const auto& s:pool.states)", begin)
    end = code.index("        std::vector<State> committed;", start)
    loop = (HERE.parent / "v6_belief_parallel/enumerate.inc").read_text()
    loop = replace(loop, "if(enemy &&", "if(split_update && enemy &&")
    code = code[:start] + loop + code[end:]
    code = replace(code, "if(sampling){\n            committed.reserve", """if(current_stream) current_stream->count(sampling ? std::min(pool.overflow_sample,sample.kept.size()) : next.size());
        if(sampling){
            committed.reserve""")
    code = replace(code,"if(committed.size()<pool.overflow_sample)committed.push_back(entry.board);","""if(committed.size()<pool.overflow_sample){
                    if(current_stream) current_stream->entry(committed.size(),entry.board);
                    committed.push_back(entry.board);
                }""")
    code = replace(code,"for(const auto& s:next)committed.push_back(s);","""for(const auto& s:next){
                if(current_stream) current_stream->entry(committed.size(),s);
                committed.push_back(s);
            }""")
    belief.write_text(code)
    search = src / "search.hpp"
    code = replace(search.read_text(),'#include "runtime.hpp"', '#include "runtime.hpp"\n#include "prefetch.hpp"')
    code = replace(code,"    bool threat_search=false;", """    StreamedBoards* completed_stream=nullptr;
    bool score_shadow=false;
    bool threat_search=false;""")
    code = replace(code,"            list=actions(node->board);","""            const auto* work=completed_stream ? completed_stream->find(node->board) : nullptr;
            if(work) completed_stream->used.insert(node->board);
            list=work ? work->moves : actions(node->board);""")
    code = replace(code,"State board=::apply(node->board,move);auto histories=node->histories;","""size_t index=boards.size();
                    State board=work ? work->children[index] : ::apply(node->board,move);
                    auto histories=node->histories;""")
    code = replace(code,'"o:"+observation(board,side)', '"o:"+(work ? work->views[index][side] : observation(board,side))')
    code = replace(code,"auto values=evaluator.children(node->board,list,boards,hard_deadline);","""Vec values;
            if (!work || score_shadow || evaluator.cache.count(to_fen(node->board))) {
                values=evaluator.children(node->board,list,boards,hard_deadline);
                if(work && score_shadow) completed_stream->measure(values,work->values);
            } else values=work->values;""")
    code = replace(code,'        actual=infos.at({me,history});','        completed_stream=nullptr;\n        actual=infos.at({me,history});')
    search.write_text(code)
    brain = src / "brain.cpp"
    code = replace(brain.read_text(),"        bool empty=false;","""        const auto envint=[](const char* name){auto v=std::getenv(name);return v?std::stoi(v):0;};
        const int streams=role=="candidate"?envint("FOW_STREAMED_SEARCH"):0;
        if(streams<0||streams>2) throw std::runtime_error("expected zero, one or two search workers");
        const int first=envint("FOW_STREAM_FIRST"),last=envint("FOW_STREAM_LAST");
        const bool audit=envint("FOW_STREAM_AUDIT"),shadow=envint("FOW_STREAM_SHADOW");
        std::vector<std::unique_ptr<Evaluator>> helpers;
        for(int i=0;i<streams;++i) helpers.emplace_back(std::make_unique<Evaluator>(opt.engine));
        bool empty=false;""")
    code = replace(code,'            if(actual!="-"){','            const double turn_started=now();\n            if(actual!="-"){')
    code = replace(code,'                auto started=now();','''                auto started=now();
                std::unique_ptr<StreamedBoards> stream;
                const bool enabled=streams && (!first||seq>=size_t(first)) && (!last||seq<=size_t(last)) && !empty;
                double closing_seconds=0.;''')
    code = replace(code,'                        if(fb_observe(&bot->belief,v.c_str(),0.)){','''                        if(enabled && &v==&views.back() && now()<deadline){
                            stream=std::make_unique<StreamedBoards>(bot->rng,deadline);
                            stream->start(helpers);
                            current_stream=stream.get(); split_update=streams==2;
                        }
                        const int status=fb_observe(&bot->belief,v.c_str(),0.);
                        current_stream=nullptr; split_update=false;
                        if(stream){
                            auto closing=now();stream->stop();stream->check();closing_seconds=now()-closing;
                        }
                        if(status){''')
    code = replace(code,"                        auto result=bot->search->solve",'''                        bot->search->completed_stream=stream.get();
                        bot->search->score_shadow=shadow;
                        auto result=bot->search->solve''')
    code = replace(code,'                m.set("beliefSeconds",elapsed);','''                bot->search->completed_stream=nullptr;
                m.set("measuredSeconds",now()-turn_started);
                m.set("streamWorkers",enabled?streams:0);m.set("closingSeconds",closing_seconds);
                if(stream) stream->report(m);
                if(audit){
                    auto digest=[](const auto& entries){
                        uint64_t hash=1;
                        for(const auto& board:entries) hash=hash*1099511628211ULL^Hash{}(board);
                        return std::to_string(hash);
                    };
                    uint64_t hash=1;
                    for(const auto& r:bot->search->roots){
                        uint64_t mass;std::memcpy(&mass,&r.sampling_mass,sizeof(mass));
                        for(uint64_t word:{uint64_t(Hash{}(r.node->board)),uint64_t(r.node->histories[0]),
                            uint64_t(r.node->histories[1]),mass}) hash=hash*1099511628211ULL^word;
                    }
                    m.text("rootDigest",std::to_string(hash));m.text("activeDigest",digest(bot->belief.states));
                    m.text("reserveDigest",digest(bot->belief.spare_boards));
                }
                m.set("beliefSeconds",elapsed);''')
    brain.write_text(code)
    exe = out / "brain"
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", brain, "-o", exe], check=True)
    return exe
