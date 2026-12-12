    struct PathForecast {
        double chance;
        std::string middle, next, action, third, fourth;
    };
    struct Target {
        State board;
        NodePtr node;
        double reach;
        int path;
    };
    std::array<MenuBank,4> menu_banks;
    int lookup_arm=-1;
    uint64_t menu_hits=0, menu_queries=0, construction_hits=0;
    static NodePtr existing(const NodePtr& node, size_t i) {
        return node && !node->children.empty()?node->children.at(i):NodePtr{};
    }
    static double prob(const NodePtr& node, size_t i, size_t n) {
        return node && node->info ? .9*node->info->rm.strategy.at(i)+.1/n : 1./n;
    }
    Metrics forecast_prepare(int arm, const std::string& action, Hist history,
                             const std::vector<PathForecast>& paths, double budget) {
        double start=now(), end=start+budget;
        const auto cpu_start=std::clock();
        if(arm<0 || arm>3 || budget<0 || budget>.5)throw std::runtime_error("bad preparation budget or arm");
        auto& bank=menu_banks.at(arm);
        bank.clear();
        const bool forecast=arm%2==0, two=arm>=2;
        struct RootTask { NodePtr node; double weight; };
        std::vector<RootTask> ordered;
        double total=0;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
            auto& n=g.roots[i].node;
            if(n->histories[me]!=history || n->children.empty())continue;
            double w=g.reach*g.chance[i];
            if(w>0){ordered.push_back({n,w});total+=w;}
        }
        std::stable_sort(ordered.begin(),ordered.end(),[](auto& a,auto& b){return a.weight>b.weight;});
        std::vector<Target> candidates;
        std::vector<double> path_mass(paths.size());
        // The common proposal set uses reached worlds; only the ranking uses forecast weights.
        // Stop at completed tasks and leave unvisited paths' mass outside the beam.
        std::vector<Target> first;
        size_t roots_seen=0;
        for(const auto& r:ordered){
            if(now()>=start+budget*.13 || roots_seen>=96)break;
            ++roots_seen;
            const auto& root=r.node;
            auto it=std::find_if(root->info->actions.begin(),root->info->actions.end(),
                                 [&](Move m){return uci(m)==action;});
            if(it==root->info->actions.end())throw std::runtime_error("sealed move missing");
            auto opp=existing(root,it-root->info->actions.begin());
            if(!opp || opp->terminal)continue;
            auto middle=observation(opp->board,me);
            auto replies=actions(opp->board);
            for(size_t j=0;j<replies.size();++j){
                auto b=::apply(opp->board,replies[j]);
                if(terminal(b))continue;
                auto view=observation(b,me);
                double reach=r.weight/total*prob(opp,j,replies.size());
                int key=-1;
                for(size_t k=0;k<paths.size();++k)
                    if(paths[k].action=="-" && paths[k].middle==middle && paths[k].next==view){key=int(k);break;}
                auto node=existing(opp,j);
                candidates.push_back({b,node,reach,key});
                if(key>=0)path_mass[key]+=reach;
                // Keep the first pair of views distinct, also when no first-horizon prediction matched.
                if(two){
                    bool offered=false;
                    for(size_t k=0;k<paths.size();++k)if(paths[k].action!="-" &&
                            paths[k].middle==middle && paths[k].next==view){offered=true;first.push_back({b,node,reach,int(k)});}
                    if(!offered)first.push_back({b,node,reach,-1});
                }
            }
        }
        if(two){
            std::stable_sort(first.begin(),first.end(),[](auto& a,auto& b){return a.reach>b.reach;});
            // Each path names one action shared across its private information set.
            // Distinct complete suffixes have disjoint events.
            for(const auto& entry:first){
                if(now()>=start+budget*.38)break;
                // A root path with no existing node can have several hidden histories. Keep
                // its probability contribution; generated records carry one copy per suffix.
                if(entry.path>=0){
                    auto& path=paths[entry.path];
                    auto legal=actions(entry.board);
                    auto i=std::find_if(legal.begin(),legal.end(),[&](Move m){return uci(m)==path.action;});
                    if(i==legal.end())continue;
                    State opp=::apply(entry.board,*i);
                    if(terminal(opp) || observation(opp,me)!=path.third)continue;
                    auto on=existing(entry.node,size_t(i-legal.begin()));
                    auto reply=actions(opp);
                    double own=prob(entry.node,size_t(i-legal.begin()),legal.size());
                    for(size_t j=0;j<reply.size();++j){
                        auto b=::apply(opp,reply[j]);
                        if(terminal(b) || observation(b,me)!=path.fourth)continue;
                        double mass=entry.reach*own*prob(on,j,reply.size());
                        path_mass[entry.path]+=mass;
                        candidates.push_back({b,existing(on,j),mass,entry.path});
                    }
                }
            }
        }
        struct Ranked {State board;double utility;};
        std::unordered_map<State,double,Hash> priorities;
        for(const auto& t:candidates){
            if(t.node && !t.node->children.empty())continue;
            double score=t.reach;
            if(forecast){
                if(t.path<0)continue;
                // Cap evidence at explored mass. Unexplored roots are never redistributed.
                score*=std::min(1.,paths[t.path].chance/std::max(1.e-15,path_mass[t.path]));
            }
            priorities[t.board]+=score;
        }
        std::vector<Ranked> ranked;
        for(auto& kv:priorities)ranked.push_back({kv.first,kv.second});
        std::sort(ranked.begin(),ranked.end(),[](const Ranked& a,const Ranked& b){
            if(a.utility!=b.utility)return a.utility>b.utility;
            return std::tie(a.board.pieces,a.board.colors,a.board.rights,a.board.promoted,a.board.ep,a.board.halfmove,a.board.fullmove,a.board.turn)
                 < std::tie(b.board.pieces,b.board.colors,b.board.rights,b.board.promoted,b.board.ep,b.board.halfmove,b.board.fullmove,b.board.turn);
        });
        size_t children=0;
        for(const auto& row:ranked){
            if(now()>=end || bank.size()>=1024 || children>=30000)break;
            try{
                auto menu=make_menu(row.board,end);
                if(children+menu.moves.size()>30000)break;
                children+=menu.moves.size();
                bank.emplace(row.board,std::move(menu));
            }catch(const Deadline&){break;}
        }
        Metrics m;m.set("seconds",now()-start);m.set("menus",bank.size());m.set("offers",ranked.size());
        m.set("children",children);m.set("rootsVisited",roots_seen);
        m.set("nativeCpuSeconds",double(std::clock()-cpu_start)/CLOCKS_PER_SEC);
        return m;
    }
