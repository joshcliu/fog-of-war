// Called by only one expansion worker, once, on the armed focal turn.
bool exchange_armed=false;
struct ExchangeStats {
    size_t opportunities=0, completed=0, expansions=0, max_captures=0;
    std::string lead, alternative;
    double seconds=0.;
};

bool follow_exchange(const NodePtr& node, int square, size_t depth, Evaluator& evaluator,
                     double end, ExchangeStats& stats) {
    stats.max_captures=std::max(stats.max_captures,depth);
    if(node->terminal || !attacked(node->board,square,node->board.turn))return true;
    if(stop || now()>=end)return false;
    // expand() publishes the entire legal reply menu and evaluates all siblings.
    // The CFR solver may decline a capture or take a king at any point.
    if(expand(node,evaluator))++stats.expansions;
    std::vector<NodePtr> captures;
    {
        std::lock_guard<std::mutex> guard(mutex);
        if(node->children.empty())return false; // other worker owns expansion
        for(size_t i=0;i<node->children.size();++i){
            if(node->info->actions[i].to==square)captures.push_back(node->children[i]);
        }
    }
    bool complete=true;
    for(const auto& child:captures){
        if(stop || now()>=end)return false;
        if(!follow_exchange(child,square,depth+1,evaluator,end,stats))complete=false;
    }
    return complete;
}

void verify_exchange(Hist history, Evaluator& evaluator, double end, ExchangeStats& stats) {
    const double began=now();
    struct Task { NodePtr node; int square; double weight; size_t rank; };
    std::vector<Task> tasks;
    {
        std::lock_guard<std::mutex> guard(mutex);
        if(actual->actions.empty())return;
        const auto& mix=actual->rm.strategy;
        const size_t lead=std::max_element(mix.begin(),mix.end())-mix.begin();
        std::vector<size_t> choices{lead};
        if(mix.size()>1){
            size_t other=lead==0?1:0;
            for(size_t i=0;i<mix.size();++i)
                if(i!=lead && actual->utilities[i]>actual->utilities[other])other=i;
            choices.push_back(other);
            stats.alternative=uci(actual->actions[other]);
        }
        stats.lead=uci(actual->actions[lead]);
        bool lead_at_risk=false;
        for(const auto& g:groups)for(size_t j=0;j<g.roots.size();++j){
            const auto& root=g.roots[j].node;
            if(root->histories[me]!=history)continue;
            for(size_t rank=0;rank<choices.size();++rank){
                size_t i=choices[rank];
                const auto move=actual->actions[i];
                const auto& child=root->children.at(i);
                int piece=child->board.kind(move.to);
                if(piece<1 || piece>4 || child->terminal || !attacked(child->board,move.to,!me))continue;
                if(rank==0)lead_at_risk=true;
                tasks.push_back({child,move.to,g.prior*g.chance[j],rank});
            }
        }
        if(!lead_at_risk)tasks.clear();
    }
    std::stable_sort(tasks.begin(),tasks.end(),[](const Task& a,const Task& b){
        if(a.weight!=b.weight)return a.weight>b.weight;
        return a.rank<b.rank;
    });
    stats.opportunities=tasks.size();
    for(const auto& task:tasks){
        if(stop || now()>=end)break;
        if(follow_exchange(task.node,task.square,0,evaluator,end,stats))++stats.completed;
    }
    stats.seconds=now()-began;
}

