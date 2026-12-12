"""Build an opt-in scorer from the pinned native worker, without editing the release."""
from pathlib import Path
import shutil
import subprocess
from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out):
    src = out / "sources"
    shutil.copytree(base, src)
    path = src / "runtime.hpp"
    code = replace(path.read_text(), "std::map<std::string,double> analyse(State",
                   "std::map<std::string,double> raw_analyse(State")
    code = replace(code, "    explicit Evaluator(", (HERE/"transaction.inc").read_text()+"\n    explicit Evaluator(")
    code = replace(code, "if(cache.size()>20000)cache.clear();", """if(cache.size()>20000)clear_score_cache();
            if(provisional && !cache_cleared)inserted_keys.push_back(key);""")
    code = replace(code, "found[text]=scores.begin()->second;", """if(provisional && !cache_cleared)inserted_moves.emplace_back(key,text);
                found[text]=scores.begin()->second;""")
    path.write_text(code)
    path = src / "draft.hpp"
    path.write_text(replace(path.read_text(), "struct CarryDraft {",
                   "struct CarryDraft {\n    std::vector<std::pair<Node*,Vec>> scores;"))
    path = src / "search.hpp"
    code = replace(path.read_text(), "bool expand(const NodePtr& node,Evaluator& evaluator)",
                   "bool expand(const NodePtr& node,Evaluator& evaluator,const Vec* prepared=nullptr)")
    code = replace(code, "auto values=evaluator.children(node->board,list,boards,hard_deadline);",
                   """auto values=prepared ? *prepared : evaluator.children(node->board,list,boards,hard_deadline);
            if(values.size()!=children.size())throw std::logic_error("root score shape");""")
    code = replace(code, "    CarryDraft prepare(", (HERE/"prefix.inc").read_text()+"\n    CarryDraft prepare(")
    code = replace(code, "for(auto& r:roots)expand(r.node,*evaluators[0]);", "expand_roots();")
    path.write_text(code)
    path = src/"brain.cpp"
    code = replace(path.read_text(), 'flag("FOW_CARRY_OVERLAP")', 'flag("FOW_ROOT_OVERLAP")')
    code = replace(code, "        std::unordered_set<size_t> enrolled;",
                   """        if(bot && (overlap || audit))bot->evaluators[0]->track_requests=true;
        std::unordered_set<size_t> enrolled;""")
    code = replace(code, "                std::future<CarryDraft> running;",
                   """                std::atomic<bool> filtered{false};
                std::future<CarryDraft> running;
                auto& primary=*bot->evaluators.front();
                const auto undo_start=primary.rolled_back;
                const bool eligible=primary.can_stage(bank);
                size_t prepared=0, consumed=0, rejected=0;
                bool scorer_error=false;
                const auto calls_before=primary.calls;
                uint64_t speculative_calls=0;""")
    code = replace(code, "if(overlap && target &&", "if(overlap && eligible && target &&")
    code = replace(code, "[tree,gen=tree->generation,h=bot->history,target_ply,deadline]{\n                                return tree->prepare(gen,h,target_ply,deadline);",
                   """[tree,h=bot->history,target_ply,deadline,&filtered]{
                                CarryDraft d;d.generation=tree->generation;d.history=h;d.ply=target_ply;d.began=now();
                                tree->score_carried(d,filtered,deadline);
                                d.ended=now();return d;""")
    code = replace(code, "                finish_filter=now();", """                finish_filter=now();filtered.store(true);""")
    code = replace(code, "try{draft=running.get();}catch(const Deadline&){}",
                   "try{draft=running.get();}catch(const Deadline&){}catch(const std::exception& e){scorer_error=true;std::cerr<<e.what()<<std::endl;}")
    code = replace(code, "if(empty || now()>=deadline)draft.reset();", """prepared=draft->scores.size();
                    if(empty || now()>=deadline)draft.reset();""")
    code = replace(code, "                if(empty && !bot->spare", """                speculative_calls=primary.calls-calls_before;
                if(!draft)primary.finish_prefix(false);
                if(empty && !bot->spare""")
    code = replace(code, "used=draft.has_value();full=used&&draft->covered;", """if(!draft)primary.finish_prefix(false);
                        bot->search->root_scores=draft ? &*draft : nullptr;
                        bot->search->consumed_scores=bot->search->rejected_prefixes=0;
                        used=draft && !draft->scores.empty();""")
    code = replace(code, "rounds,!rounds,deadline,draft?&*draft:nullptr);", "rounds,!rounds,deadline);")
    code = replace(code, "choice=uci(result.first);m=std::move(result.second);", """consumed=bot->search->consumed_scores;
                        rejected=bot->search->rejected_prefixes;
                        choice=uci(result.first);m=std::move(result.second);""")
    code = replace(code, "                if(prefix){", """                primary.finish_prefix(false);
                bot->search->root_scores=nullptr;
                m.set("scoreReady",prepared);m.set("scoreUsed",consumed);m.set("prefixMismatch",rejected);
                m.flag("scorerError",scorer_error);
                m.set("prefixRollbacks",primary.rolled_back-undo_start);m.set("earlyUci",speculative_calls);
                m.set("scoreEligible",int(eligible));m.set("journalSeconds",primary.journal_seconds);
                m.set("restoreSeconds",primary.restore_seconds);m.set("restores",primary.restores);
                if(audit)m.text("uciReceipt",std::to_string(primary.receipt));
                if(prefix){""")
    path.write_text(code)
    binary=out/"brain"
    subprocess.run(["c++","-std=c++17","-O3","-pthread",path,"-o",binary],check=True)
    return binary

