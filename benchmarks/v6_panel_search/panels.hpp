// Both instances see the same private belief. All mutable search state is local to a lane.
#pragma once
#include <future>
#include <unordered_set>

namespace obscuro {
inline size_t common_action(const Vec& first,const Vec& second,size_t primary) {
    if(first.empty() || first.size()!=second.size() || primary>=first.size())
        throw std::runtime_error("Invalid search-panel menu");
    for(auto& v : {std::cref(first),std::cref(second)})
        for(double u : v.get()) if(!std::isfinite(u)) throw std::runtime_error("Nonfinite panel utility");
    const double high0 = *std::max_element(first.begin(),first.end());
    const double high1 = *std::max_element(second.begin(),second.end());
    auto regret=[&](size_t a){return std::max(high0-first[a],high1-second[a]);};
    size_t best=primary;
    for(size_t a=0;a<first.size();a++) if(regret(a)<regret(best)) best=a;
    return best;
}

class Panels {
    using Answer=std::pair<Move,Metrics>;
    Agent& bot;
    bool consensus;
    Recall other_recall;
    Hist other_history=0;
    RNG other_rng;
    std::vector<std::unique_ptr<Evaluator>> engines;
    std::unique_ptr<Search> other;
    std::vector<std::string> actual_events;
    bool audit;

    std::optional<Answer> run(Search& search,Hist history,double seconds,int rounds,double deadline) {
        try {return search.solve(bot.belief,history,seconds,rounds,false,deadline);}
        catch(const Deadline&) {return std::nullopt;}
    }

    static std::unordered_set<State,Hash> worlds(const Search& s,Hist history) {
        std::unordered_set<State,Hash> result;
        for(const auto& r:s.roots) if(r.node->histories[s.me]==history) result.insert(r.node->board);
        return result;
    }

    static bool current_values(const Search& s,Hist history,uint64_t before) {
        if(!s.actual || s.iterations<=before) return false;
        for(const auto& g:s.groups) if(g.reach>0)
            for(size_t i=0;i<g.roots.size();++i)
                if(g.chance[i]>0 && g.roots[i].node->histories[s.me]==history) return true;
        return false;
    }
public:
    Panels(Agent& agent,bool combine):bot(agent),consensus(combine),other_rng(agent.options.seed^0x35ea2c8af0132d1dULL),
            audit(std::getenv("FOW_PANEL_AUDIT")!=nullptr) {
        if(bot.evaluators.size()!=2) throw std::runtime_error("Expected two V6 engines");
        engines.push_back(std::move(bot.evaluators.back()));
        bot.evaluators.pop_back();
        bot.options.worlds=128;
        bot.reset_search();
        bot.search->fixed_settling=5;
        reset();
    }

    void reset() {
        auto generation=other?other->generation:0;
        other=std::make_unique<Search>(bot.side,other_recall,engines,other_rng,128);
        other->paper_v2=true;
        other->generation=generation;
        other->fixed_settling=5;
        bot.search->fixed_settling=5;
    }
    void event(const std::string& value) {
        other_history=other_recall.append(other_history,value);
        if(audit) actual_events.push_back(value);
    }
    Answer solve(double seconds,int rounds,double deadline) {
        if(rounds%2) throw std::runtime_error("Even fixed-work budget required for panels");
        const auto it0=bot.search->iterations,it1=other->iterations;
        auto running=std::async(std::launch::async,[&]{return run(*other,other_history,seconds,rounds/2,deadline);});
        auto primary=run(*bot.search,bot.history,seconds,rounds/2,deadline);
        auto secondary=running.get();
        if(!primary) {bot.reset_search();bot.search->fixed_settling=5;}
        if(!secondary) reset();
        if(!primary && !secondary) throw Deadline("Neither panel ready");
        Move chosen=primary?primary->first:secondary->first;
        Metrics m=primary?std::move(primary->second):std::move(secondary->second);
        m.text("panelMode",consensus?"consensus":"primary");
        m.text("panelPrimary",primary?uci(primary->first):"-");m.text("panelSecondary",secondary?uci(secondary->first):"-");
        const bool disagreed=primary && secondary && uci(primary->first)!=uci(secondary->first);
        m.flag("panelDisagreed",disagreed);
        bool comparable=false;
        if(primary && secondary) {
            const auto& p=*bot.search->actual;const auto& q=*other->actual;
            if(p.actions.size()!=q.actions.size()) throw std::runtime_error("Panel menu size mismatch");
            size_t index=p.actions.size();
            for(size_t i=0;i<p.actions.size();++i){
                if(uci(p.actions[i])!=uci(q.actions[i])) throw std::runtime_error("Panel legal menus differ");
                if(uci(p.actions[i])==uci(primary->first))index=i;
            }
            comparable=current_values(*bot.search,bot.history,it0) && current_values(*other,other_history,it1);
            if(audit){
                Metrics left,right;
                for(size_t i=0;i<p.actions.size();++i){
                    left.set(uci(p.actions[i]),p.utilities[i]);
                    right.set(uci(p.actions[i]),q.utilities[i]);
                }
                m.fields["panelLeftValues"]=left.json();
                m.fields["panelRightValues"]=right.json();
            }
            if(disagreed && comparable) {
                size_t alternative=common_action(p.utilities,q.utilities,index);
                m.text("panelCompromise",uci(p.actions[alternative]));
                if(consensus) chosen=p.actions[alternative];
            }
            auto a=worlds(*bot.search,bot.history),b=worlds(*other,other_history);
            size_t overlap=0;for(const auto& state:a) overlap+=b.count(state);
            m.set("panelOverlap",overlap);m.set("panelPrimaryDistinct",a.size());m.set("panelSecondaryDistinct",b.size());
            m.set("panelSecondaryIterations",other->iterations-it1);
            m.fields["panelSecondaryExpansions"]=secondary->second.fields.at("expansions");
        }
        m.flag("panelComparable",comparable);
        m.set("panelSecondaryEngineCalls",engines[0]->calls);
        if(primary && uci(chosen)!=uci(primary->first)) {
            m.fields["panelOriginalStrategy"]=m.fields.at("strategy");
            m.fields["strategy"]="{"+quote(uci(chosen))+":1}";
            m.set("mixedActions",1);
        }
        if(audit){
            // Recover the actual private transcript independently from each search's history interner.
            for(const auto& pair:{std::make_pair(&bot.recall,bot.history),std::make_pair(&other_recall,other_history)}){
                Hist tip=0;
                for(const auto& e:actual_events) tip=pair.first->links.at({tip,e});
                if(tip!=pair.second) throw std::runtime_error("Consumed panel history mismatch");
            }
            m.set("panelAuditedEvents",actual_events.size());
        }
        return {chosen,std::move(m)};
    }
};
}
