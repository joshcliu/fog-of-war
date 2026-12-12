// Compare two moves across private opponent response policies on v6's live tree.
namespace lab {
struct ReplySet {
    Vec mixture,utility;
    std::vector<Move> actions;
    double mass=0.;
};
struct Branch {
    int arm;
    std::string key;
    Vec values;
    double native,weight;
};
inline bool initial_history(const NodePtr& root, bool opponent,std::string& key) {
    std::vector<const State*> path;
    for(auto link=root->trail;link;link=link->previous)path.push_back(&link->position);
    if(path.empty()||ply(*path.back())!=0)return false;
    // The trail starts at the standard initial board in these initial-position games.
    static const State initial=Pool(true,1).states.front();
    if(!(*path.back()==initial))return false;
    std::reverse(path.begin(),path.end());
    key=observation(*path.front(),opponent);
    for(size_t i=1;i<path.size();++i){
        if(path[i-1]->turn==opponent){
            std::string own;int matches=0;
            moves(*path[i-1],opponent,[&](Move m){
                if(::apply(*path[i-1],m)==*path[i]){++matches;own=uci(m);}
            });
            if(matches!=1)return false;
            key+="a"+own;
        }
        key+="o"+observation(*path[i],opponent);
    }
    return true;
}
inline void rank_pair(Agent& agent,Move native,Metrics& metrics,double deadline) {
    auto& search=*agent.search;const auto& info=*search.actual;
    metrics.text("teacherChoice",uci(native));metrics.text("teacherStatus","incomplete");
    if(info.actions.size()<2)return;
    size_t selected=0;
    while(selected<info.actions.size() && uci(info.actions[selected])!=uci(native))++selected;
    if(selected==info.actions.size())throw std::runtime_error("chosen move missing from own infoset");
    size_t alternative=selected==0?1:0;
    for(size_t i=0;i<info.actions.size();++i)
        if(i!=selected && info.utilities[i]>info.utilities[alternative])alternative=i;
    metrics.text("teacherAlternative",uci(info.actions[alternative]));
    std::array<size_t,2> idx={selected,alternative};
    std::map<std::string,ReplySet> groups;
    std::vector<Branch> entries;
    double total=0.,covered=0.,missing_delta=0.,known_mass=0.,expanded_mass=0.;
    size_t roots=0;
    for(auto& g:search.groups)for(size_t i=0;i<g.roots.size();++i){
        check_time(deadline);
        const auto& r=g.roots[i].node;
        if(r->histories[agent.side]!=agent.history)continue;
        const double w=g.reach*g.chance[i];
        if(w<=0)continue;
        if(r->children.size()!=info.actions.size())throw std::runtime_error("unexpanded root");
        total+=w;
        auto left=r->children[idx[0]],right=r->children[idx[1]];
        std::string past;
        const bool known=initial_history(r,!agent.side,past);
        const bool expanded=(left->terminal || !left->children.empty()) && (right->terminal || !right->children.empty());
        if(known)known_mass+=w;
        if(expanded)expanded_mass+=w;
        if(!expanded || !known){
            missing_delta+=w*(value(right,deadline)-value(left,deadline));
            continue;
        }
        covered+=w;++roots;
        for(int arm:{0,1}){
            auto child=r->children[idx[arm]];
            if(child->terminal){
                entries.push_back({arm,"",{},child->value,w});continue;
            }
            std::string k=past+"o"+observation(child->board,!agent.side);
            auto& group=groups[k];const auto& menu=child->info->actions;
            if(group.actions.empty()){
                group.actions=menu;group.mixture.resize(menu.size());group.utility.resize(menu.size());
            }
            if(menu.size()!=group.actions.size())throw std::runtime_error("private menu length differs");
            Vec q;
            for(size_t m=0;m<menu.size();++m){
                if(uci(group.actions[m])!=uci(menu[m]))throw std::runtime_error("private menu differs");
                q.push_back(value(child->children[m],deadline));
                group.mixture[m]+=w*child->info->rm.strategy[m];
                group.utility[m]+=w*q.back();
            }
            group.mass+=w;
            entries.push_back({arm,std::move(k),std::move(q),0.,w});
        }
    }
    if(total<=0)return;
    std::array<double,3> delta={missing_delta,missing_delta,missing_delta};
    for(const auto& b:entries){
        check_time(deadline);
        const double sign=b.arm?1.:-1.;
        if(b.key.empty()){for(auto& d:delta)d+=sign*b.weight*b.native;continue;}
        const auto& g=groups.at(b.key);
        auto mode=std::max_element(g.mixture.begin(),g.mixture.end())-g.mixture.begin();
        auto best=std::min_element(g.utility.begin(),g.utility.end())-g.utility.begin();
        delta[0]+=sign*b.weight*dot(b.values,g.mixture)/g.mass;
        delta[1]+=sign*b.weight*b.values[mode];
        delta[2]+=sign*b.weight*b.values[best];
    }
    metrics.set("teacherKnownMass",known_mass/total);metrics.set("teacherExpandedMass",expanded_mass/total);
    metrics.set("teacherCovered",covered/total);metrics.set("teacherRoots",roots);
    metrics.set("teacherReplySets",groups.size());
    for(size_t i=0;i<delta.size();++i)metrics.set("teacherDelta"+std::to_string(i),delta[i]/total);
    metrics.text("teacherStatus","complete");
    if(covered>0 && *std::min_element(delta.begin(),delta.end())>.01*total)
        metrics.text("teacherChoice",uci(info.actions[alternative]));
}
}
