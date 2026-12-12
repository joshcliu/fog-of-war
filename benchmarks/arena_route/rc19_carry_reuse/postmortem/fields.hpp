// Independent component fingerprints, calculated in fixed order before the first iteration.
std::string component_witness(const Pool& b) const {
    constexpr size_t fields=15;
    std::array<uint64_t,fields> d{};
    d.fill(1469598103934665603ULL);
    auto add=[&](size_t i,uint64_t x){d[i]^=x;d[i]*=1099511628211ULL;};
    auto real=[&](size_t k,double n){uint64_t x;std::memcpy(&x,&n,sizeof(x));add(k,x);};
    for(size_t i=0;i<b.states.size();++i){
        add(0,Hash{}(b.states[i]));
        if(i<b.weights.size())real(1,b.weights[i]);
    }
    for(auto& r:roots){
        const auto& n=r.node;
        add(2,Hash{}(n->board));
        for(auto h:n->histories)add(3,h);
        add(3,n->info?n->info->identity.second:0);
        add(4,n->terminal);real(4,n->value);add(4,n->trail->depth);add(4,n->trail->previous!=nullptr);
        add(5,n->children.size());real(6,r.mass);real(6,r.like);real(6,r.counter_reach);
        real(6,r.opponent_reach);real(6,r.gift);real(6,r.sampling_mass);add(6,r.fresh);add(6,r.by_weight);if(r.alternate)real(6,*r.alternate);
        for(size_t i=0;i<n->children.size();++i){const auto& c=n->children[i];
            add(5,Recall::digest(uci(n->info->actions[i])));add(7,Hash{}(c->board));for(auto h:c->histories)add(8,h);
            add(8,c->info?c->info->identity.second:0);add(9,c->terminal);add(9,c->trail->depth);add(9,c->trail->previous!=nullptr);
            real(10,c->value);
        }
    }
    for(auto& g:groups){add(11,g.roots.size());real(12,g.alt);real(13,g.prior);real(14,g.reach);
        for(auto v:g.chance)real(14,v);
        for(auto&r:g.roots){add(11,Hash{}(r.node->board));for(auto h:r.node->histories)add(11,h);}
    }
    std::ostringstream ss;for(auto x:d)ss<<x<<',';return ss.str();
}
