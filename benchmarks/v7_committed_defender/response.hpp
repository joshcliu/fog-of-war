// Price the target's next decision on the completed private tree.
namespace committed_defender {
using namespace obscuro;
using Distribution = std::map<std::string,double>;

inline Vec project(const Info& info, double hard_rate) {
    const Vec& p=info.rm.strategy;
    if (!info.rm.updates || p.size()<2) return p;
    std::vector<size_t> idx(p.size());
    std::iota(idx.begin(),idx.end(),0);
    std::stable_sort(idx.begin(),idx.end(),[&](size_t a,size_t b){return p[a]>p[b];});
    // An opponent's uninformative tie gives us no reason to prefer the first UCI.
    if (p[idx[0]]-p[idx[1]]<=1e-12 || p[idx[0]]>=1.-1e-12) return p;
    Vec projected(p.size(),0.);
    double residual=1.;
    for(size_t j=1;j<std::min(size_t(3),idx.size());++j) {
        projected[idx[j]]=(1.-hard_rate)*p[idx[j]];
        residual-=projected[idx[j]];
    }
    projected[idx[0]]=residual;
    return projected;
}

struct Readout {
    Distribution raw,model;
    double lift=0., changed_mass=0., projected_mass=0., exposed_loss=0., won=0.;
};

inline Metrics json(const Distribution& dist) {
    Metrics m;for(const auto& [key,p]:dist)m.set(key,p);return m;
}

inline Readout measure(Search& s,const WeightedRoots& roots,size_t index,double rate,double deadline,
                       bool forecast,bool price) {
    Readout out;
    uint64_t visits=0;
    for(const auto& [node,mass]:roots) {
        check_time(deadline);
        const auto child=node->children.at(index);
        if(child->terminal) {
            if(forecast){out.raw["END"]+=mass;out.model["END"]+=mass;}
            if(child->value<0.)out.exposed_loss+=mass;
            if(child->value>0.)out.won+=mass;
            continue;
        }
        auto info=child->info;
        if(!info && forecast) {
            auto it=s.infos.find({!s.me,child->histories[!s.me]});
            if(it!=s.infos.end())info=it->second;
        }
        if(!info) {
            if(!forecast)continue;
            const auto legal=actions(child->board);
            if(legal.empty())throw std::runtime_error("no replies on nonterminal root");
            for(auto a:legal){auto name=uci(a);out.raw[name]+=mass/legal.size();out.model[name]+=mass/legal.size();}
            continue;
        }
        if(info->identity!=Identity{!s.me,child->histories[!s.me]})
            throw std::runtime_error("wrong reply information set");
        if(forecast) {
            const auto legal=actions(child->board);
            if(legal.size()!=info->actions.size() || !std::equal(legal.begin(),legal.end(),info->actions.begin(),
                    [](Move a,Move b){return uci(a)==uci(b);}))
                throw std::runtime_error("reply actions disagree on an information set");
        }
        const auto& p=info->rm.strategy;
        const auto q=project(*info,rate);
        bool changed=false;
        for(size_t i=0;i<p.size();++i) {
            if(forecast){auto key=uci(info->actions[i]);out.raw[key]+=mass*p[i];out.model[key]+=mass*q[i];}
            double delta=q[i]-p[i];
            if(std::abs(delta)<=1e-12)continue;
            changed=true;
            if(price && !child->children.empty())
                out.lift+=mass*delta*value_visit(child->children.at(i),deadline,visits);
        }
        if(changed) {
            out.projected_mass+=mass;
            if(!child->children.empty())out.changed_mass+=mass;
        }
    }
    return out;
}

inline WeightedRoots support(const Agent& bot) {
    const auto& s=*bot.search;
    if(!s.actual || s.actual->identity!=Identity{s.me,bot.history})
        throw std::runtime_error("stale reply readout");
    WeightedRoots roots;
    double sum=0.;
    for(const auto& entry:s.weighted_roots(true)) {
        if(entry.first->info!=s.actual)continue;
        if(!std::isfinite(entry.second) || entry.second<0.)throw std::runtime_error("invalid private reach");
        if(entry.second>0.){roots.push_back(entry);sum+=entry.second;}
    }
    for(auto& entry:roots)entry.second/=sum;
    return roots;
}

inline size_t index_of(const Info& info,const std::string& name) {
    for(size_t i=0;i<info.actions.size();++i)if(uci(info.actions[i])==name)return i;
    throw std::runtime_error("requested illegal private action");
}

inline Metrics forecast(Agent& bot,const std::string& action,double rate) {
    auto roots=support(bot);
    Metrics out;out.set("roots",roots.size());
    if(roots.empty())return out;
    auto& s=*bot.search;
    auto f=measure(s,roots,index_of(*s.actual,action),rate,infinity,true,false);
    out.fields["raw"]=json(f.raw).json();out.fields["model"]=json(f.model).json();
    out.set("changedMass",f.projected_mass);out.set("pricedMass",f.changed_mass);
    return out;
}

inline Move choose(Agent& bot, Move native, double rate, double deadline, Metrics& m) {
    const double started=now();
    try {
        const auto roots=support(bot);
        if(roots.empty()){m.text("commitStatus","no weighted roots");return native;}
        auto& s=*bot.search;
        auto& info=*s.actual;
        const auto base=index_of(info,uci(native));
        std::vector<Readout> scores;
        for(size_t i=0;i<info.actions.size();++i)scores.push_back(measure(s,roots,i,rate,deadline,false,true));
        size_t pick=base;double best=0.;
        for(size_t i=0;i<scores.size();++i) {
            if(scores[base].won>=1.-1e-9 || (scores[i].exposed_loss>=1.-1e-9 && scores[base].exposed_loss<1.-1e-9))continue;
            // Keep ordinary play unless the modeled change itself pays for the native utility gap.
            double premium=scores[i].lift-scores[base].lift-std::max(0.,info.utilities[base]-info.utilities[i]);
            if(premium>best+1e-9){pick=i;best=premium;}
        }
        check_time(deadline);
        m.text("commitStatus","complete");m.text("commitNative",uci(native));m.set("commitGain",best);
        m.set("commitBaseLift",scores[base].lift);m.set("commitSelectedLift",scores[pick].lift);
        m.set("commitSelectedMass",scores[pick].changed_mass);m.set("commitSeconds",now()-started);
        return info.actions[pick];
    } catch(const Deadline&) {
        m.text("commitStatus","expired");m.set("commitSeconds",now()-started);return native;
    }
}
}
