// An inactive boundary retains its tree and the backed-up value under the last
// strategy. Restore every boundary before harvesting the next observation.
std::vector<NodePtr> dormant;
size_t folded=0, protected_nodes=0, duplicates=0, awoken=0, scanned=0;
double decay_seconds=0.;
void wake_boundaries(){
    awoken=dormant.size();
    for(auto& n:dormant)n->asleep=false;
    dormant.clear();folded=protected_nodes=duplicates=scanned=0;decay_seconds=0.;
}
void fold_duplicates(Hist history,double deadline){
    if(!use_decay || own_turn>12)return;
    const double start=now(), stop_at=std::min(start+.040,deadline);
    std::map<std::tuple<Hist,size_t,int>,size_t> counts;
    std::unordered_set<const Node*> examined;
    auto inspect=[&](const NodePtr& n){
        if(n->board.turn!=me || !n->info || n->children.size()<2 || !examined.insert(n.get()).second)return;
        if(std::none_of(n->children.begin(),n->children.end(),[](auto& c){return !c->children.empty() && !c->asleep;}))return;
        ++scanned;
        size_t best=0,runner=1;
        auto score=[&](size_t i){return n->children[i]->value;};
        if(score(runner)>score(best))std::swap(best,runner);
        for(size_t i=2;i<n->children.size();++i){
            if(score(i)>score(best)){runner=best;best=i;}else if(score(i)>score(runner))runner=i;
        }
        const auto& p=n->info->rm.strategy;
        const size_t preferred=std::max_element(p.begin(),p.end())-p.begin();
        bool costly=score(best)-score(runner)<.05 || best!=preferred;
        auto dangerous=[](const NodePtr& reply){
            if(reply->terminal)return true;
            if(reply->children.empty())return false;
            double expectation=0.,worst=1.;
            for(size_t j=0;j<reply->children.size();++j){
                const auto& c=reply->children[j];
                if(c->terminal && c->value<0.)return true;
                expectation+=reply->info->rm.strategy[j]*c->value;
                worst=std::min(worst,c->value);
            }
            return expectation-worst>=.25;
        };
        if(costly || dangerous(n->children[best]) || dangerous(n->children[runner])){++protected_nodes;return;}
        const int band=(score(best)>.25)-(score(best)<-.25);
        size_t rank=++counts[{n->histories[me],best,band}];
        size_t k=static_cast<size_t>(std::sqrt(double(rank)));
        if(k*k==rank)return; // retain 1, 4, 9, ... representatives as the class grows
        ++duplicates;
        for(const auto& c:n->children){
            if(c->children.empty() || c->asleep || dangerous(c))continue;
            double cached=value(c,stop_at);
            check_time(stop_at);
            dormant.push_back(c);c->sleep_value=cached;c->sleep_passes=0;c->asleep=true;++folded;
        }
    };
    try{
        // Visit current decisions and the next private decisions reached under them.
        for(const auto& r:roots){
            check_time(stop_at);
            if(r.node->histories[me]!=history)continue;
            inspect(r.node);
            for(const auto& reply:r.node->children){
                if(reply->asleep)continue;
                for(const auto& next:reply->children){check_time(stop_at);inspect(next);}
            }
        }
    }catch(const Deadline&){}
    decay_seconds+=now()-start;
}
