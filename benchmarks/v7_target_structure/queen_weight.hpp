// Offline intervention, called after release search has stopped all expansion workers.
namespace queen_weight {
using namespace obscuro;

struct InfoState {
    Info* info;
    PRM rm;
    Vec utilities, cf_values;
    explicit InfoState(Info* p):info(p),rm(p->rm),utilities(p->utilities),cf_values(p->cf_values){}
    void restore() const { info->rm=rm; info->utilities=utilities; info->cf_values=cf_values; }
};

struct Snapshot {
    Search& search;
    std::vector<Group> groups;
    std::vector<InfoState> infos;
    std::vector<std::pair<Node*,bool>> nodes;
    uint64_t iterations;
    double pmax, deadline;
    explicit Snapshot(Search& s):search(s),groups(s.groups),iterations(s.iterations),
                                pmax(s.pmax),deadline(s.hard_deadline) {
        std::unordered_set<Info*> seen_infos;
        auto save=[&](Info* p){if(p && seen_infos.insert(p).second) infos.emplace_back(p);};
        save(s.selector.get());
        save(s.actual.get());
        std::unordered_set<Node*> seen;
        std::vector<Node*> todo;
        for(const auto& r:s.roots) todo.push_back(r.node.get());
        while(!todo.empty()){
            auto n=todo.back(); todo.pop_back();
            if(!seen.insert(n).second) continue;
            nodes.emplace_back(n,n->fresh);
            save(n->info.get());
            for(const auto& child:n->children) todo.push_back(child.get());
        }
    }
    void restore(){
        search.groups=groups;
        for(const auto& v:infos) v.restore();
        for(const auto& item:nodes) item.first->fresh=item.second;
        search.iterations=iterations;
        search.pmax=pmax;
        search.hard_deadline=deadline;
    }
    ~Snapshot(){restore();}
};

struct Branch {
    double actual_chance=0., queen_chance=0.;
    bool has_queen=false, risky=false;
    size_t matched=0;
};
inline Branch describe(const Group& g, Hist h, bool side){
    Branch out;
    for(size_t j=0;j<g.roots.size();++j){
        const auto& n=*g.roots[j].node;
        if(n.histories[side]!=h) continue;
        ++out.matched;
        out.actual_chance+=g.chance[j];
        if(n.board.colors[true]&n.board.pieces[4]&bit(24)){
            out.queen_chance+=g.chance[j]; out.has_queen=true;
        }
        if(!n.info || n.children.size()!=n.info->actions.size())
            throw std::runtime_error("unexpanded actual root");
        for(size_t a=0;a<n.children.size();++a){
            auto move=uci(n.info->actions[a]);
            if((move=="g8f6" || move=="c7c5") && n.children[a]->terminal && n.children[a]->value<0)
                out.risky=true;
        }
    }
    return out;
}

inline Metrics run(Search& s,Hist hist){
    Metrics report;
    Snapshot snap(s);
    const auto calls=[&](){uint64_t n=0;for(auto& e:s.evaluators)n+=e->calls;return n;};
    const auto evals=calls(), expansions=s.expansions;
    std::vector<Branch> branches;
    int target=-1, placebo=-1;
    for(size_t i=0;i<s.groups.size();++i){
        branches.push_back(describe(s.groups[i],hist,s.me));
        if(branches.back().has_queen){
            if(target>=0){report.text("excluded","queen spans multiple groups");return report;}
            target=int(i);
        }
    }
    if(target<0 || branches[target].queen_chance<=0.){
        report.text("excluded","no positive queen root chance");return report;
    }
    const auto& q=branches[target];
    double closest=infinity;
    for(size_t i=0;i<branches.size();++i){
        const auto& b=branches[i];
        if(int(i)==target || b.risky || b.actual_chance<=0) continue;
        const double gap=std::abs(q.actual_chance-b.actual_chance)
                         +std::abs(s.groups[target].prior-s.groups[i].prior);
        if(gap<closest){closest=gap; placebo=int(i);}
    }
    if(placebo<0){report.text("excluded","no matched harmless group");return report;}
    const double donor=1.-s.groups[target].prior-s.groups[placebo].prior, delta=.03;
    if(donor<=delta){report.text("excluded","insufficient common donors");return report;}
    report.set("targetGroup",target); report.set("placeboGroup",placebo);
    report.set("targetPrior",s.groups[target].prior); report.set("placeboPrior",s.groups[placebo].prior);
    report.set("targetActualChance",q.actual_chance); report.set("targetQueenChance",q.queen_chance);
    report.set("placeboActualChance",branches[placebo].actual_chance);
    report.set("nodes",snap.nodes.size()); report.set("infos",snap.infos.size());
    report.set("nativeIterations",snap.iterations);
    for(const std::string arm:{"ordinary","queen","placebo","repeat"}){
        snap.restore(); s.hard_deadline=infinity;
        if(arm=="queen" || arm=="placebo"){
            for(size_t i=0;i<s.groups.size();++i){
                if(int(i)!=target && int(i)!=placebo) s.groups[i].prior *= (donor-delta)/donor;
            }
            s.groups[arm=="queen"?target:placebo].prior+=delta;
        }
        double mass=0., actual_mass=0.;
        for(size_t i=0;i<s.groups.size();++i){
            mass+=s.groups[i].prior; actual_mass+=s.groups[i].prior*branches[i].actual_chance;
        }
        if(std::abs(mass-1.)>1e-8 || !(actual_mass>0)) throw std::runtime_error("invalid prior mass");
        s.update_reaches();
        Metrics a;
        a.set("queenShare",s.groups[target].prior*q.queen_chance/actual_mass);
        std::vector<bool> stable(s.actual->actions.size(),true);
        auto rng=s.rng;
        mass_probe_visits=0;
        mass_probe_enabled=true;
        for(int pass=1;pass<=512;++pass){
            s.iteration();
            if(pass>=256){
                for(size_t j=0;j<stable.size();++j) stable[j]=stable[j]&&s.actual->rm.strategy[j]>0;
            }
        }
        mass_probe_enabled=false;
        const Vec policy=purified(s.actual->rm.strategy,stable,s.pmax==0.);
        const size_t action=s.pmax==0.?draw(policy,rng):size_t(std::max_element(policy.begin(),policy.end())-policy.begin());
        a.text("choice",uci(s.actual->actions[action]));
        Metrics strategy;
        for(size_t j=0;j<policy.size();++j) strategy.set(uci(s.actual->actions[j]),policy[j]);
        a.fields["policy"]=strategy.json();
        a.set("visits",mass_probe_visits); a.set("passes",s.iterations-snap.iterations);
        if(calls()!=evals || s.expansions!=expansions) throw std::runtime_error("tree expanded in frozen fork");
        report.fields[arm]=a.json();
    }
    if(report.fields.at("repeat")!=report.fields.at("ordinary")) throw std::runtime_error("snapshot replay differs");
    return report;
}
}
