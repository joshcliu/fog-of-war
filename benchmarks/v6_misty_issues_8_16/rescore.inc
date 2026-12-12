U lost_piece=0;
    struct Rescore {
        size_t boards=0, leaves=0, changed=0;
        bool eligible=false, timeout=false, applied=false;
        double seconds=0.;
    };
    Rescore rescore(const Pool& belief,Hist history) {
        Rescore stats;
        if(belief.states.empty() || belief.states.size()>32 || !lost_piece ||
           !can_recapture(lost_piece,belief.states.front(),actual->actions))return stats;
        std::unordered_set<State,Hash> permitted(belief.states.begin(),belief.states.end());
        for(const auto& root:roots)
            if(root.node->histories[me]==history && !permitted.count(root.node->board))return stats;
        stats.eligible=true;
        double start=now(), end=std::min(start+.25,hard_deadline-.1);
        std::unordered_map<State,Vec,Hash> menus;
        std::vector<std::pair<NodePtr,double>> updates;
        try{
            for(const auto& root:roots){
                check_time(end);
                auto& n=root.node;
                if(n->histories[me]!=history)continue;
                auto pending=[](const NodePtr& child){return !child->terminal && child->children.empty();};
                if(std::none_of(n->children.begin(),n->children.end(),pending))continue;
                auto it=menus.find(n->board);
                if(it==menus.end()){
                    std::vector<State> children;
                    for(const auto& c:n->children)children.push_back(c->board);
                    auto values=evaluators.front()->children(n->board,n->info->actions,children,end,4);
                    it=menus.emplace(n->board,std::move(values)).first;
                }
                for(size_t a=0;a<n->children.size();++a)
                    if(pending(n->children[a]))updates.emplace_back(n->children[a],it->second[a]*(me?1:-1));
            }
            check_time(end);
            for(const auto& change:updates){
                stats.changed+=std::abs(change.first->value-change.second)>1e-12;
                change.first->value=change.second;
            }
            stats.leaves=updates.size();stats.applied=!updates.empty();
        }catch(const Deadline&){stats.timeout=true;}
        stats.boards=menus.size();stats.seconds=now()-start;
        return stats;
    }
