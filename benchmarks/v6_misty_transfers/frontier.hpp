// Included after Node and before Search. Call under Search::mutex.
struct ExchangeFrontier {
    std::unordered_map<const Node*, std::weak_ptr<Node>> pending;
    uint64_t selections=0, offers=0, slots=0, stale=0, redirects=0, completed=0;

    void offer(const NodePtr& root, const State& parent, const std::vector<Move>& actions,
               const std::vector<NodePtr>& children, double direction, double best) {
        constexpr int value[] = {1,3,3,5,9,0};
        std::optional<std::tuple<double,int,int,int,int>> best_key;
        for(size_t i=0;i<actions.size();++i){
            const auto& m=actions[i];
            double score=direction*children[i]->value;
            if(children[i]->terminal || score<best-.125)continue;
            int kind=parent.kind(m.to);
            int gain=(kind<0?0:value[kind])+(m.promotion<0?0:value[m.promotion]-1);
            if(gain<3)continue;
            auto key=std::make_tuple(-score,-gain,m.from,m.to,m.promotion);
            if(!best_key || key<*best_key){best_key=key;pending[root.get()]=children[i];}
        }
        if(best_key)++offers;
    }
    bool select(const NodePtr& root, NodePtr& leaf) {
        if(++selections%4)return false;
        auto it=pending.find(root.get());
        if(it==pending.end())return false;
        ++slots;
        auto candidate=it->second.lock();
        pending.erase(it);
        if(candidate==leaf)return false;
        if(!candidate || candidate->terminal || candidate->expanding || !candidate->children.empty()){
            ++stale;return false;
        }
        leaf=std::move(candidate);++redirects;return true;
    }
};
