// Runs only on an isolated copy of a completed v7 decision.
namespace reply_depth {
using namespace obscuro;
constexpr int batches=8, slots=8, updates=8;

struct Option {
    NodePtr node;
    double key;
};

inline void offer(std::vector<Option>& choices, const NodePtr& node, double mass, RNG& rng) {
    if (mass<=0. || node->terminal || !node->children.empty()) return;
    double u=1.-std::generate_canonical<double,53>(rng);
    choices.push_back({node,-std::log(u)/mass});
}

inline int expand_choices(Search& s, std::vector<Option>& choices) {
    std::stable_sort(choices.begin(),choices.end(),[](const auto& a,const auto& b){return a.key<b.key;});
    int opened=0;
    for (auto& o:choices) {
        if (s.expand(o.node,*s.evaluators.front()) && ++opened==slots) break;
    }
    return opened;
}

inline WeightedRoots private_roots(Search& s, Hist history) {
    WeightedRoots roots;
    for (auto& g:s.groups) for (size_t i=0;i<g.roots.size();++i) {
        auto n=g.roots[i].node;
        double w=g.reach*g.chance[i];
        if (n->histories[s.me]!=history || w<=0.) continue;
        if (n->info!=s.actual || n->children.size()!=s.actual->actions.size())
            throw std::runtime_error("inconsistent private root");
        roots.emplace_back(n,w);
    }
    return roots;
}

// Nominate the competing move with the greatest reach-weighted upside over
// the policy leader. Only worlds preferring that move receive targeted work.
inline int disputed_replies(Search& s,const WeightedRoots& roots,RNG& rng) {
    auto& policy=s.actual->rm.strategy;
    if (policy.size()<2) return 0;
    size_t lead=std::max_element(policy.begin(),policy.end())-policy.begin();
    Vec total(policy.size(),0.);
    std::vector<Vec> gains;
    for (auto& [node,w]:roots) {
        double ref=value(node->children[lead]);
        Vec gap(policy.size(),0.);
        for (size_t a=0;a<gap.size();++a) if (a!=lead) {
            gap[a]=std::max(0.,value(node->children[a])-ref);
            total[a]+=w*gap[a];
        }
        gains.push_back(std::move(gap));
    }
    size_t rival=std::max_element(total.begin(),total.end())-total.begin();
    if (total[rival]<=0.) return 0;
    std::vector<Option> choices;
    for (size_t i=0;i<roots.size();++i) {
        auto& [node,w]=roots[i];
        for (size_t a:{lead,rival}) offer(choices,node->children[a],w*gains[i][rival],rng);
    }
    return expand_choices(s,choices);
}

// After our move and a plausible opponent reply, open our legal responses.
// The opponent distribution belongs to its simulated private information set.
inline int followups(Search& s,const WeightedRoots& roots,RNG& rng) {
    auto& policy=s.actual->rm.strategy;
    std::vector<Option> choices;
    for (auto& [node,w]:roots) for (size_t a=0;a<policy.size();++a) {
        auto reply=node->children[a];
        if (reply->children.empty()) continue;
        auto& opp=reply->info->rm.strategy;
        double mass=w*(.8*policy[a]+.2/policy.size());
        for (size_t b=0;b<opp.size();++b)
            offer(choices,reply->children[b],mass*(.9*opp[b]+.1/opp.size()),rng);
    }
    return expand_choices(s,choices);
}

inline bool ordinary(Search& s,RNG& rng,int& rescues) {
    auto before=s.expansions;
    for (int i=0;i<96;++i) {
        s.expand_once(*s.evaluators.front(),rng);
        if (s.expansions!=before) return true;
    }
    // Native selection can repeatedly visit a fresh or terminal leaf. Use the
    // same breadth-first fallback in all arms to match successful expansions.
    std::vector<NodePtr> queue;
    for (auto& g:s.groups) for (auto& r:g.roots) queue.push_back(r.node);
    for (size_t i=0;i<queue.size();++i) {
        auto n=queue[i];
        if (n->terminal) continue;
        if (n->children.empty() && s.expand(n,*s.evaluators.front())) {++rescues;return true;}
        queue.insert(queue.end(),n->children.begin(),n->children.end());
    }
    return false;
}

inline Metrics run(Agent& actor,const std::string& mode,uint64_t seed) {
    const bool guided=mode=="guided" || mode=="both", deep=mode=="deep" || mode=="both";
    if (!guided && !deep && mode!="ordinary") throw std::runtime_error("unknown probe");
    auto& s=*actor.search;
    if (!s.actual || s.actual->identity!=Identity{s.me,actor.history}) throw std::runtime_error("stale decision");
    // This child exits after the probe; all live actors keep their own deadlines.
    s.hard_deadline=infinity;
    auto initial=private_roots(s,actor.history);
    const auto before=s.expansions, iterations=s.iterations, calls=s.evaluators.front()->calls;
    Metrics result;
    result.set("rootPaths",initial.size());
    RNG native(seed),guide(seed+1),depth(seed+2),choice_rng(seed+3);
    std::vector<bool> stable(s.actual->actions.size(),true);
    int guided_count=0,deep_count=0,rescues=0;
    bool complete=!initial.empty();
    lab_work::active=true;
    lab_work::base_ply=initial.empty()?0:ply(initial.front().first->board);
    for (int batch=0;batch<batches && complete;++batch) {
        const auto roots=private_roots(s,actor.history);
        for (int half=0;half<2 && complete;++half) {
            int opened=0;
            if (half==0 && guided) {opened=disputed_replies(s,roots,guide);guided_count+=opened;}
            if (half==1 && deep) {opened=followups(s,roots,depth);deep_count+=opened;}
            for (;opened<slots;++opened) if (!ordinary(s,native,rescues)) {complete=false;break;}
        }
        if (complete) for (int i=0;i<updates;++i) {
            s.iteration();
            if (batch>=batches/2) for (size_t a=0;a<stable.size();++a)
                stable[a]=stable[a] && s.actual->rm.strategy[a]>0.;
        }
    }
    lab_work::active=false;
    result.flag("complete",complete);
    result.set("menus",s.expansions-before);result.set("updates",s.iterations-iterations);
    result.set("guided",guided_count);result.set("followups",deep_count);result.set("rescues",rescues);
    result.set("scoredChildren",lab_work::children);result.set("engineCalls",s.evaluators.front()->calls-calls);
    result.set("replyMenus",lab_work::reply);result.set("ourResponseMenus",lab_work::responses);
    result.set("beyondResponse",lab_work::beyond);result.set("maxDepth",lab_work::max_depth);
    result.set("cfrVisits",lab_work::cfr);result.set("valueVisits",lab_work::values);
    if (complete) {
        if (s.expansions-before!=128 || s.iterations-iterations!=64) throw std::runtime_error("unmatched work");
        auto policy=purified(s.actual->rm.strategy,stable,s.pmax==0.);
        auto a=s.pmax==0.?draw(policy,choice_rng):size_t(std::max_element(policy.begin(),policy.end())-policy.begin());
        result.text("selected",uci(s.actual->actions[a]));
        result.fields["rootPolicy"]=array_json(policy);
    }
    return result;
}
}
