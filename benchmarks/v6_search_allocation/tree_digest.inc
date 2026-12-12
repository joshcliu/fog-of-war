    // Address-independent fingerprint used to detect divergence in lab fixtures.
    std::string lab_tree_digest() const {
        uint64_t hash=1469598103934665603ULL;
        auto item=[&](uint64_t x){hash=(hash^x)*1099511628211ULL;};
        auto number=[&](double x){uint64_t u;std::memcpy(&u,&x,sizeof(u));item(u);};
        auto vec=[&](const Vec& v){item(v.size());for(auto x:v)number(x);};
        auto regret=[&](const PRM& r){vec(r.q);vec(r.pred);vec(r.strategy);item(r.updates);};
        auto info=[&](const Info& i){
            item(i.identity.first);item(i.identity.second);item(i.visits);regret(i.rm);
            vec(i.utilities);vec(i.cf_values);vec(i.count);vec(i.mean);vec(i.m2);vec(i.selected);
            for(auto m:i.actions){item(m.from);item(m.to);item(m.promotion+1);}
        };
        std::function<void(const NodePtr&)> walk=[&](const NodePtr& n){
            if(n->expanding)throw std::runtime_error("unfinished expansion at allocation boundary");
            item(Hash{}(n->board));item(n->histories[0]);item(n->histories[1]);
            item(n->fresh);item(n->terminal);number(n->value);item(n->children.size());
            for(const auto& child:n->children)walk(child);
        };
        for(const auto& r:roots){
            walk(r.node);number(r.counter_reach);number(r.opponent_reach);number(r.gift);number(r.sampling_mass);
        }
        for(const auto& i:infos)info(*i.second);
        for(const auto& g:groups){vec(g.chance);regret(g.enter);number(g.alt);number(g.prior);number(g.reach);number(g.value);}
        if(selector)info(*selector);
        item(recall.next);item(recall.links.size());item(step);item(iterations);item(expansions);
        auto copy=rng;item(copy());for(auto& e:evaluators){item(e->cache.size());item(e->calls);}
        std::ostringstream result;result<<std::hex<<hash;return result.str();
    }
