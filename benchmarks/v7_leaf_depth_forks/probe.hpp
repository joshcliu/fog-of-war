namespace leaf_depth {
using namespace obscuro;
struct Entry {NodePtr node; double key; size_t ordinal;};

inline Metrics run(Agent& bot,const std::string& mode,uint64_t seed) {
    const int depth=mode=="depth1"?1:mode=="depth4"?4:0;
    if(!depth)throw std::runtime_error("invalid leaf depth");
    auto& s=*bot.search;
    if(!s.actual || s.actual->identity!=Identity{s.me,bot.history})throw std::runtime_error("stale tree");
    s.hard_deadline=infinity;
    RNG rng(seed),commit(seed+1);
    std::vector<Entry> candidates;
    std::unordered_set<const Node*> seen;
    std::function<void(const NodePtr&,double)> visit=[&](const NodePtr& n,double mass){
        if(n->children.empty() || mass<=0 || !seen.insert(n.get()).second)return;
        const auto& policy=n->info->rm.strategy;
        if(std::any_of(n->children.begin(),n->children.end(),[](const auto& child){
            return child->children.empty() && !child->terminal;
        })){
            double key=-std::log(1.-std::generate_canonical<double,53>(rng))/mass;
            candidates.push_back({n,key,candidates.size()});
        }
        for(size_t i=0;i<policy.size();++i)visit(n->children[i],mass*(.9*policy[i]+.1/policy.size()));
    };
    size_t roots=0;
    for(auto& g:s.groups)for(size_t i=0;i<g.roots.size();++i){
        auto n=g.roots[i].node;double w=g.reach*g.chance[i];
        if(n->histories[s.me]==bot.history && w>0){++roots;visit(n,w);}
    }
    const size_t count=std::min<size_t>(32,candidates.size());
    std::partial_sort(candidates.begin(),candidates.begin()+count,candidates.end(),[](const Entry& a,const Entry& b){
        return a.key<b.key || (a.key==b.key && a.ordinal<b.ordinal);
    });
    auto& eval=*s.evaluators.front();
    // Both clones start their rescoring job with identical empty UCI and FEN caches.
    eval.shutdown();eval.cache.clear();eval.lab_depth=depth;eval.lab_strict=true;
    auto calls=eval.calls, castles=eval.castle_fallbacks, ex=s.expansions, it=s.iterations;
    size_t leaves=0,changed=0;
    double abs_delta=0.;
    uint64_t layout=14695981039346656037ULL, scores=14695981039346656037ULL;
    auto hash=[](uint64_t& h,uint64_t w){for(int i=0;i<8;++i){h^=w&255;h*=1099511628211ULL;w>>=8;}};
    for(size_t i=0;i<count;++i){
        const auto& n=candidates[i].node;
        hash(layout,Hash{}(n->board));hash(layout,n->histories[0]);hash(layout,n->histories[1]);
        std::vector<State> children;for(const auto& child:n->children)children.push_back(child->board);
        auto values=eval.children(n->board,n->info->actions,children,infinity);
        for(size_t a=0;a<n->children.size();++a){
            auto& c=n->children[a];
            if(c->terminal || !c->children.empty())continue;
            hash(layout,a);hash(layout,Hash{}(c->board));++leaves;
            double v=values[a]*(s.me?1.:-1.);
            abs_delta+=std::abs(v-c->value);changed+=std::abs(v-c->value)>1e-10;
            uint64_t bits;std::memcpy(&bits,&v,sizeof(bits));hash(scores,bits);
            c->value=v;
        }
    }
    std::vector<bool> stable(s.actual->actions.size(),true);
    for(int i=0;i<64;++i){
        s.iteration();
        if(i>=32)for(size_t a=0;a<stable.size();++a)stable[a]=stable[a] && s.actual->rm.strategy[a]>0.;
    }
    if(s.expansions!=ex || s.iterations-it!=64)throw std::runtime_error("layout or solve count changed");
    auto policy=purified(s.actual->rm.strategy,stable,s.pmax==0.);
    size_t a=s.pmax==0.?draw(policy,commit):std::max_element(policy.begin(),policy.end())-policy.begin();
    Metrics m;m.flag("complete",leaves>0);m.set("updates",64);m.set("rootPaths",roots);
    m.set("depth",depth);m.set("menus",count);m.set("leafCount",leaves);m.set("changedVsStored",changed);
    m.set("meanAbsoluteChangeVsStored",leaves?abs_delta/leaves:0.);m.set("engineCalls",eval.calls-calls);
    m.set("castlingFallbacks",eval.castle_fallbacks-castles);m.text("layout",std::to_string(layout));
    m.text("leafFingerprint",std::to_string(scores));m.text("selected",uci(s.actual->actions[a]));
    m.fields["rootPolicy"]=array_json(policy);return m;
}
}
