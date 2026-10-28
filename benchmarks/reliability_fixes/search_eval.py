"""Opt-in search/evaluator reliability patch for an isolated incumbent snapshot.

The enclosing builder adds Options::reliability_fixes and the CLI switch before
calling patch(). No live or frozen source is changed by importing this module.
"""
import difflib
from pathlib import Path


def patch(snapshot: Path) -> list[str]:
    changes: list[str] = []

    def edit(name, replacements):
        path = snapshot / "native" / name
        before = text = path.read_text()
        for old, new in replacements:
            if text.count(old) != 1:
                raise ValueError(f"Reliability patch expected one {name} anchor: {old[:100]!r}")
            text = text.replace(old, new, 1)
        path.write_text(text)
        changes.extend(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
                                            fromfile="a/native/" + name, tofile="b/native/" + name))

    edit("runtime.hpp", [
        ("    std::map<std::string,double> analyse(State state,int multipv,double deadline) {",
         "    std::map<std::string,double> analyse(State state,int multipv,double deadline,\n"
         "                                         std::optional<double>* orthodox_terminal=nullptr) {\n"
         "        if(orthodox_terminal)orthodox_terminal->reset();"),
        ("            std::map<std::string,double> scores;\n            double end=",
         "            std::map<std::string,double> scores;\n"
         "            std::optional<double> no_pv_score;bool no_root_move=false;\n            double end="),
        ('                if(line.rfind("bestmove ",0)==0)break;',
         '                if(line.rfind("bestmove ",0)==0){\n'
         '                    no_root_move=line=="bestmove (none)"||line=="bestmove 0000";break;\n'
         '                }'),
        ("                if(score&&!move.empty())scores[move]=std::tanh(*score*(state.turn?1:-1)/600.);\n            }return scores;",
         "                if(score&&!move.empty())scores[move]=std::tanh(*score*(state.turn?1:-1)/600.);\n"
         "                else if(orthodox_terminal&&score)no_pv_score=std::tanh(*score*(state.turn?1:-1)/600.);\n"
         "            }\n"
         "            // A direct orthodox terminal leaf has a score but no PV. This\n"
         "            // is an evaluator approximation, never a native FoW terminal.\n"
         "            if(orthodox_terminal&&no_root_move&&scores.empty()&&no_pv_score)\n"
         "                *orthodox_terminal=no_pv_score;\n"
         "            return scores;"),
        ("    bool zero=false; // Deterministic evaluator for differential fixtures only.",
         "    bool zero=false; // Deterministic evaluator for differential fixtures only.\n"
         "    bool reliability_fixes=false;\n"
         "    uint64_t orthodox_terminal_fallbacks=0;"),
        ("                auto scores=analyse(children_[i],1,deadline);castle_fallbacks++;\n"
         '                if(scores.empty())throw std::runtime_error("Empty castling evaluation");\n'
         "                found[text]=scores.begin()->second;",
         "                std::optional<double> orthodox_terminal;\n"
         "                auto scores=analyse(children_[i],1,deadline,reliability_fixes?&orthodox_terminal:nullptr);castle_fallbacks++;\n"
         "                if(scores.empty()){\n"
         '                    if(!orthodox_terminal)throw std::runtime_error("Empty castling evaluation");\n'
         "                    found[text]=*orthodox_terminal;orthodox_terminal_fallbacks++;\n"
         "                }else found[text]=scores.begin()->second;"),
    ])

    edit("search.hpp", [
        ("    bool king_sampling=false;",
         "    bool king_sampling=false;\n"
         "    bool reliability_fixes=false,reuse_valid=true;\n"
         "    Vec completed_strategy;std::vector<bool> completed_support;\n"
         "    double completed_pmax=0.;uint64_t completed_policy_iterations=0;\n"
         "    size_t actual_root_count=0;bool completed_policy_available=false;\n"
         "#ifdef FOW_RELIABILITY_TESTS\n"
         "    // Deterministic fault injection after the first CFR pass of a selected\n"
         "    // iteration. The normal build contains neither field nor branch.\n"
         "    int test_abort_iteration=-1;\n"
         "    bool test_expire_construction=false;\n"
         "    bool test_expire_finalization=false;\n"
         "#endif"),
        ("    void update_reaches() {",
         "    void remember_completed_policy(const std::vector<bool>& stable,bool seen,uint64_t count) {\n"
         "        completed_strategy=actual->rm.strategy;\n"
         "        if(seen)completed_support=stable;else completed_support.assign(completed_strategy.size(),false);\n"
         "        completed_pmax=pmax;completed_policy_iterations=count;completed_policy_available=true;\n"
         "    }\n"
         "    void update_reaches() {"),
        ('        phase="root-evaluation";',
         '        phase="root-evaluation";\n'
         "#ifdef FOW_RELIABILITY_TESTS\n"
         "        // Expire after construction owns roots, before any usable policy.\n"
         "        if(test_expire_construction){hard_deadline=now()-1.;check_time(hard_deadline);}\n"
         "#endif"),
        ("        actual=infos.at({me,history});",
         "        actual=infos.at({me,history});\n"
         "        if(reliability_fixes)actual_root_count=in_actual+picked.size();"),
        ("        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);\n        Vec enters;",
         "        cfr_pass(weighted_roots(true),me,me,true,hard_deadline);\n"
         "#ifdef FOW_RELIABILITY_TESTS\n"
         "        if(reliability_fixes&&test_abort_iteration>=0&&iterations==uint64_t(test_abort_iteration)){\n"
         "            // Expose a distinct incomplete root policy to ensure the test\n"
         "            // checks rollback rather than coincidentally equal actions.\n"
         "            actual->rm.strategy.assign(actual->actions.size(),0.);actual->rm.strategy.back()=1.;\n"
         "            hard_deadline=now()-1.;\n"
         "        }\n"
         "#endif\n"
         "        Vec enters;"),
        ("        hard_deadline=deadline;double start=now();auto bi=iterations,be=expansions;",
         "        hard_deadline=deadline;double start=now();auto bi=iterations,be=expansions;\n"
         "        if(reliability_fixes){\n"
         '            if(!reuse_valid)throw std::runtime_error("Invalid search reuse was not reset");\n'
         "            completed_policy_available=false;completed_policy_iterations=0;\n"
         "        }"),
        ("        std::vector<std::thread> workers;",
         "        if(reliability_fixes)remember_completed_policy(stable,seen,0);\n"
         "        std::vector<std::thread> workers;"),
        ("                    try{iteration();}catch(const Deadline&){break;}\n                    completed++;record_support();",
         "                    try{iteration();}catch(const Deadline&){if(reliability_fixes)reuse_valid=false;break;}\n"
         "                    completed++;record_support();\n"
         "                    if(reliability_fixes)remember_completed_policy(stable,seen,iterations-bi);"),
        ("                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);",
         "                    if(reliability_fixes){\n"
         "                        try{expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);}\n"
         "                        catch(const Deadline&){reuse_valid=false;break;}\n"
         "                    }else{expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);}"),
        ("            try{iteration();}catch(const Deadline&){break;}\n            record_support();if(!rounds&&now()>=settle_end)break;",
         "            try{iteration();}catch(const Deadline&){if(reliability_fixes)reuse_valid=false;break;}\n"
         "            record_support();\n"
         "            if(reliability_fixes)remember_completed_policy(stable,seen,iterations-bi);\n"
         "            if(!rounds&&now()>=settle_end)break;"),
        ('        phase="final-policy";',
         '        phase="final-policy";\n'
         "#ifdef FOW_RELIABILITY_TESTS\n"
         "        if(test_expire_finalization)hard_deadline=now()-1.;\n"
         "#endif"),
        ("        Vec played=purified(actual->rm.strategy,stable,pmax==0.);\n"
         "        size_t choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());\n"
         "        WeightedRoots weighted;Vec weights;size_t actual_count=0;\n"
         "        for(auto& r:roots)actual_count+=r.node->histories[me]==history;\n"
         "        for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)if(g.roots[i].node->histories[me]==history){\n"
         "            weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);weights.push_back(g.reach*g.chance[i]);\n"
         "        }\n"
         "        weights=normalized(std::move(weights));previous_value=0.;\n"
         "        for(size_t i=0;i<weighted.size();i++)previous_value+=weights[i]*value(weighted[i].first,hard_deadline);",
         "        Vec played;size_t choice,actual_count=0;\n"
         "        if(reliability_fixes){\n"
         '            if(!completed_policy_available)throw Deadline("No completed root policy");\n'
         "            played=purified(completed_strategy,completed_support,completed_pmax==0.);\n"
         "            choice=completed_pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());\n"
         "            actual_count=actual_root_count;\n"
         "            // Reuse bookkeeping is transactional and optional. Never walk\n"
         "            // the tree after a partially completed solver iteration.\n"
         "            if(reuse_valid){\n"
         "                try{\n"
         "                    check_time(hard_deadline);WeightedRoots weighted;Vec weights;uint64_t visited=0;\n"
         "                    for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){\n"
         "                        if((++visited&127)==0)check_time(hard_deadline);\n"
         "                        if(g.roots[i].node->histories[me]==history){\n"
         "                            weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);\n"
         "                            weights.push_back(g.reach*g.chance[i]);\n"
         "                        }\n"
         "                    }\n"
         "                    check_time(hard_deadline);weights=normalized(std::move(weights));double next_value=0.;\n"
         "                    for(size_t i=0;i<weighted.size();i++)next_value+=weights[i]*value(weighted[i].first,hard_deadline);\n"
         "                    check_time(hard_deadline);previous_value=next_value;\n"
         "                }catch(const Deadline&){reuse_valid=false;}\n"
         "            }\n"
         "        }else{\n"
         "            played=purified(actual->rm.strategy,stable,pmax==0.);\n"
         "            choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());\n"
         "            WeightedRoots weighted;Vec weights;\n"
         "            for(auto& r:roots)actual_count+=r.node->histories[me]==history;\n"
         "            for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++)if(g.roots[i].node->histories[me]==history){\n"
         "                weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);weights.push_back(g.reach*g.chance[i]);\n"
         "            }\n"
         "            weights=normalized(std::move(weights));previous_value=0.;\n"
         "            for(size_t i=0;i<weighted.size();i++)previous_value+=weights[i]*value(weighted[i].first,hard_deadline);\n"
         "        }"),
        ('        Metrics m;m.text("implementation","cpp");',
         '        Metrics m;m.text("implementation","cpp");\n'
         '        if(reliability_fixes){m.flag("searchReuseValid",reuse_valid);m.flag("finalPolicyRescued",!reuse_valid);\n'
         '            m.set("completedPolicyIterations",completed_policy_iterations);m.set("completedPolicyPmax",completed_pmax);\n'
         '            m.fields["completedRootStrategy"]=array_json(completed_strategy);}')
    ])

    edit("adaptive.hpp", [
        ("        search->king_sampling=options.king_roots;",
         "        search->king_sampling=options.king_roots;\n"
         "        search->reliability_fixes=options.reliability_fixes;\n"
         "        for(auto& evaluator:evaluators)evaluator->reliability_fixes=options.reliability_fixes;"),
        ('                double cleanup=now();reset_search();\n'
         '                recall.prune({history},std::min(hard_end-.005,now()+.02));\n'
         '                last_metrics.set("cleanupSeconds",now()-cleanup);',
         '                if(options.reliability_fixes){\n'
         '                    // Destruction waits for a funded fresh search; recall\n'
         '                    // collection remains in budgeted construction.\n'
         '                    search->reuse_valid=false;\n'
         '                    last_metrics.flag("searchReuseValid",false);\n'
         '                    last_metrics.flag("searchCleanupDeferred",true);\n'
         '                    last_metrics.set("cleanupSeconds",0.);\n'
         '                }else{\n'
         '                double cleanup=now();reset_search();\n'
         '                recall.prune({history},std::min(hard_end-.005,now()+.02));\n'
         '                last_metrics.set("cleanupSeconds",now()-cleanup);\n'
         '                }'),
        ("        if(solved&&options.risk_guard>=0&&turn_end-now()>.005){",
         "        if(solved&&(!options.reliability_fixes||search->reuse_valid)&&options.risk_guard>=0&&turn_end-now()>.005){"),
        ("        if(solved&&options.continuations&&turn_end-now()>.01){",
         "        if(solved&&(!options.reliability_fixes||search->reuse_valid)&&options.continuations&&turn_end-now()>.01){"),
        ('        last_metrics.set("stockfishCalls",calls);last_metrics.set("castlingEvalFallbacks",castles);',
         '        last_metrics.set("stockfishCalls",calls);last_metrics.set("castlingEvalFallbacks",castles);\n'
         '        if(options.reliability_fixes){uint64_t terminals=0;for(auto& e:evaluators)terminals+=e->orthodox_terminal_fallbacks;\n'
         '            last_metrics.set("orthodoxTerminalLeafFallbacks",terminals);}')
    ])
    edit("obscuro.cpp", [
        ("        if(!diagnostic.empty())return probe",
         '        if(options.reliability_fixes&&!options.adaptive)throw std::runtime_error("Reliability fixes require research mode");\n'
         "        if(!diagnostic.empty())return probe")
    ])
    return changes
