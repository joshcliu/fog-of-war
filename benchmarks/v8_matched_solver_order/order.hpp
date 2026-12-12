// The common actor evaluates the entire extension once, then hides it before fork().
// Each copy sees exactly the same ordering, legal children, and frozen leaf scores.
namespace solver_order {
using namespace obscuro;
constexpr size_t batches = 8, passes_per_batch = 8, max_menus = 128;

struct Menu {
    NodePtr node;
    std::shared_ptr<Info> before_info, after_info;
    double before_value, after_value;
    bool before_fresh, followup;
    std::vector<NodePtr> children;
};
static std::vector<Menu> menus;
static std::string frozen_digest;
static bool ready = false;

inline void hash_word(uint64_t& hash, uint64_t value) {
    for (int i = 0; i < 8; ++i) { hash ^= value & 255; hash *= 1099511628211ULL; value >>= 8; }
}
inline std::string fingerprint() {
    uint64_t hash = 14695981039346656037ULL;
    for (const auto& m : menus) {
        hash_word(hash, Hash{}(m.node->board));
        hash_word(hash, m.node->histories[0]); hash_word(hash, m.node->histories[1]);
        hash_word(hash, m.followup); hash_word(hash, m.node->children.size());
        for (const auto& child : m.node->children) {
            hash_word(hash, Hash{}(child->board));
            uint64_t bits;
            static_assert(sizeof(bits) == sizeof(child->value));
            std::memcpy(&bits, &child->value, sizeof(bits));
            hash_word(hash, bits);
        }
    }
    return std::to_string(hash);
}

inline bool add(Search& s, const NodePtr& node, bool followup) {
    if (node->terminal || !node->children.empty() || menus.size()==max_menus) return false;
    Menu m{node,node->info,nullptr,node->value,0.,node->fresh,followup,{}};
    if (!s.expand(node,*s.evaluators.front())) return false;
    m.after_info=node->info; m.after_value=node->value;
    menus.push_back(std::move(m));
    return true;
}

struct DeadlineScope {
    Search& search;
    double previous;
    explicit DeadlineScope(Search& s):search(s),previous(s.hard_deadline) { search.hard_deadline=infinity; }
    ~DeadlineScope() { search.hard_deadline=previous; }
};

inline Metrics prepare(Agent& actor, uint64_t seed) {
    auto& s=*actor.search;
    if (ready || !menus.empty() || !s.actual || s.actual->identity != Identity{s.me,actor.history})
        throw std::runtime_error("invalid neutral planner state");
    DeadlineScope no_cutoff(s);
    RNG rng(seed);
    std::vector<NodePtr> roots;
    Vec cumulative;
    double total=0.;
    for (const auto& g:s.groups) for (size_t i=0;i<g.roots.size();++i) {
        auto root=g.roots[i].node;
        double weight=g.reach*g.chance[i];
        if (root->histories[s.me]!=actor.history || weight<=0.) continue;
        if (root->info!=s.actual) throw std::runtime_error("unexpected root information set");
        roots.push_back(root); cumulative.push_back(total+=weight);
    }
    Vec own=s.actual->rm.strategy;
    for (auto& v:own) v=.8*v+.2/own.size();
    size_t attempts=0;
    for (; !roots.empty() && menus.size()<max_menus && attempts<8192; ++attempts) {
        if (attempts%64==0 && s.memory_pressure()) break;
        double draw_root=std::generate_canonical<double,53>(rng)*total;
        size_t i=std::upper_bound(cumulative.begin(),cumulative.end(),draw_root)-cumulative.begin();
        auto reply=roots[std::min(i,roots.size()-1)]->children[draw(own,rng)];
        add(s,reply,false);
        if (reply->children.empty() || menus.size()==max_menus) continue;
        Vec weights=reply->info->rm.strategy;
        for (size_t j=0;j<weights.size();++j) {
            const auto& follow=reply->children[j];
            if (follow->terminal || !follow->children.empty()) { weights[j]=0.; continue; }
            auto view=s.infos.find({s.me,follow->histories[s.me]});
            double uncertainty=1.;
            if (view!=s.infos.end()) {
                const auto& policy=view->second->rm.strategy;
                uncertainty-=*std::max_element(policy.begin(),policy.end());
            }
            weights[j]=(.9*weights[j]+.1/weights.size())*(1.+uncertainty);
        }
        if (std::accumulate(weights.begin(),weights.end(),0.)>0.)
            add(s,reply->children[draw(normalized(std::move(weights)),rng)],true);
    }
    frozen_digest=fingerprint();
    size_t children=0, followups=0;
    for (auto it=menus.rbegin();it!=menus.rend();++it) {
        auto& m=*it; children+=m.node->children.size(); followups+=m.followup;
        m.children.swap(m.node->children);
        m.node->info=m.before_info; m.node->value=m.before_value; m.node->fresh=m.before_fresh;
    }
    ready=true;
    Metrics out; out.set("menus",menus.size()); out.set("children",children); out.set("followups",followups);
    out.set("attempts",attempts); out.text("fingerprint",frozen_digest); return out;
}

inline Metrics solve(Agent& actor, const std::string& mode, const std::string& native, uint64_t seed) {
    if (!ready || (mode!="batch" && mode!="alternating")) throw std::runtime_error("missing common menu plan");
    auto& s=*actor.search; DeadlineScope no_cutoff(s);
    const auto info=s.actual;
    std::vector<bool> stable(info->actions.size(),true);
    size_t exposed=0, children=0, passes=0;
    solver_work::cfr=solver_work::values=0; solver_work::enabled=true;
    auto baseline=s.iterations;
    const auto calls=actor.evaluators.front()->calls;
    for (size_t batch=1;batch<=batches;++batch) {
        size_t target=(mode=="batch")?menus.size():batch*menus.size()/batches;
        while (exposed<target) {
            auto& m=menus[exposed++];
            if (!m.node->children.empty() || m.children.empty()) throw std::runtime_error("bad reveal");
            m.node->children.swap(m.children); children+=m.node->children.size();
            m.node->info=m.after_info; m.node->value=m.after_value; m.node->fresh=true;
        }
        for (size_t i=0;i<passes_per_batch;++i) {
            s.iteration(); ++passes;
            for (size_t a=0;a<stable.size();++a) stable[a]=stable[a] && info->rm.strategy[a]>0.;
        }
    }
    solver_work::enabled=false;
    const auto digest=fingerprint();
    if (digest!=frozen_digest || exposed!=menus.size() || passes!=s.iterations-baseline ||
        actor.evaluators.front()->calls!=calls) throw std::runtime_error("unmatched fixed work");
    auto policy=purified(info->rm.strategy,stable,s.pmax==0.);
    RNG choose(seed+1);
    size_t move=s.pmax==0.?draw(policy,choose):std::max_element(policy.begin(),policy.end())-policy.begin();
    Metrics out; out.text("native",native); out.text("selected",uci(info->actions.at(move)));
    out.set("menus",exposed); out.set("children",children); out.set("completedUpdates",passes);
    out.set("cfrNodeVisits",solver_work::cfr); out.set("valueNodeVisits",solver_work::values);
    out.text("fingerprint",digest); out.fields["rootPolicy"]=array_json(info->rm.strategy);
    menus.clear(); ready=false; return out;
}
}
