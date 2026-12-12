// Diagnostic only. Called serially before solver iterations, after gadget construction.
std::string transition_witness() const {
    uint64_t hash=1469598103934665603ULL;
    auto add=[&](uint64_t word){for(int i=0;i<8;++i){hash^=uint8_t(word>>(i*8));hash*=1099511628211ULL;}};
    auto real=[&](double x){uint64_t bits;std::memcpy(&bits,&x,sizeof(bits));add(bits);};
    auto state=[&](const State& s){
        for(auto v:s.pieces)add(v);for(auto v:s.colors)add(v);
        add(s.turn);add(s.promoted);add(s.rights);add(s.halfmove);add(s.fullmove);add(s.ep+1);
    };
    auto node=[&](const NodePtr& n){
        state(n->board);add(n->histories[0]);add(n->histories[1]);add(n->terminal);
        real(n->value);add(n->children.size());
        add(n->trail->depth);add(n->trail->previous!=nullptr);
        if(n->info){add(1);add(n->info->identity.first);add(n->info->identity.second);}
        else add(0);
    };
    add(roots.size());
    for(const auto& r:roots){
        node(r.node);real(r.mass);real(r.like);real(r.counter_reach);real(r.opponent_reach);
        real(r.gift);real(r.sampling_mass);add(r.fresh);add(r.by_weight);
        add(bool(r.alternate));if(r.alternate)real(*r.alternate);
        for(size_t i=0;i<r.node->children.size();++i){
            add(Recall::digest(uci(r.node->info->actions.at(i))));node(r.node->children.at(i));
        }
    }
    add(groups.size());
    for(const auto& g:groups){
        add(g.roots.size());real(g.alt);real(g.prior);real(g.reach);
        for(auto p:g.chance)real(p);
        for(const auto& r:g.roots){state(r.node->board);add(r.node->histories[0]);add(r.node->histories[1]);}
    }
    return std::to_string(hash);
}
