// The caller holds the search mutex. Siblings in this group share the opponent's
// history before we move. A matching child ID also checks what they observed after it.
static NodePtr missing_reply_world(const Group& group,const NodePtr& base,bool me) {
    if(base->terminal || base->children.empty() || group.roots.size()>64)return {};
    NodePtr best;
    double greatest=0.;
    for(size_t i=0;i<group.roots.size();++i){
        const auto& root=group.roots[i].node;
        if(group.chance[i]<=0. || !root->info)continue;
        for(size_t a=0;a<root->children.size();++a){
            const auto& child=root->children[a];
            const double mass=group.chance[i]*root->info->rm.strategy[a];
            if(mass<=greatest || child->histories[!me]!=base->histories[!me] ||
                    child->terminal || child->expanding || !child->children.empty() || child->board==base->board)continue;
            greatest=mass;best=child;
        }
    }
    return best;
}
