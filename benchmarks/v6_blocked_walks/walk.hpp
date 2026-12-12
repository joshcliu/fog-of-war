struct WalkLog {
    uint64_t attempts=0, fresh=0, terminal=0, busy=0, race=0;
    uint64_t ordinary=0, offered=0, redirected=0, streak=0;
    uint64_t sampled=0, sampled_blocks=0;
    double wait_seconds=0., selection_seconds=0., blocked_seconds=0.;
};

// Caller holds the tree mutex. A pending leaf has no children and no exact terminal value.
inline NodePtr sibling_leaf(const NodePtr& parent,size_t excluded) {
    if(!parent || parent->fresh || !parent->info || parent->children.empty())return {};
    const auto& info=*parent->info;
    if(!info.rm.updates)return {};
    double best=*std::max_element(info.utilities.begin(),info.utilities.end());
    size_t pick=parent->children.size();
    for(size_t i=0;i<parent->children.size();++i){
        const auto& candidate=parent->children[i];
        if(i==excluded || candidate->terminal || candidate->expanding || !candidate->children.empty())continue;
        if(info.rm.strategy[i]<=0 && info.utilities[i]<best-.10)continue;
        if(pick==parent->children.size() || info.utilities[i]>info.utilities[pick])pick=i;
    }
    return pick<parent->children.size()?parent->children[pick]:NodePtr{};
}
