// This research hook runs on the sealed move, after both expansion threads have joined.
    struct WorkItem { NodePtr node; double mass; };
    struct WorkReceipt { std::weak_ptr<Node> node; int horizon; double seconds; };
    using Work = std::vector<WorkItem>;
    using Menus = std::map<Hist, Work>;
    std::vector<WorkReceipt> prepared;
    int follow_turn = 0;
    double remaining_credit = 0.;
    double ordinary_grant = 0.;

    static void by_mass(Work& items) {
        std::stable_sort(items.begin(),items.end(),[](const auto& a,const auto& b){ return a.mass>b.mass; });
    }
    void prepare_node(const NodePtr& node, int horizon) {
        if(node->terminal || !node->children.empty())return;
        const double t=now();
        if(expand(node,*evaluators.front()) && horizon>0)
            prepared.push_back({node,horizon,now()-t});
    }
    // Each reply distribution lives at the opponent's own information set.
    // A small uniform component keeps counterplay in the allocation.
    Menus replies(Work parents,double end) {
        Menus groups_out;
        by_mass(parents);
        for(auto& item:parents){
            if(now()>=end)break;
            const auto& node=item.node;
            if(node->terminal)continue;
            try { prepare_node(node,0); } catch(const Deadline&) {break;}
            for(size_t i=0;i<node->children.size();++i){
                const auto& child=node->children[i];
                if(child->terminal)continue;
                const double mass=item.mass*(.9*node->info->rm.strategy[i]+.1/node->children.size());
                groups_out[child->histories[me]].push_back({child,mass});
            }
        }
        return groups_out;
    }

    struct OptionsAhead { std::vector<size_t> actions; double priority = 0.; };
    OptionsAhead options_ahead(Work& items) {
        by_mass(items);
        double mass=0.,evaluated=0.; Vec means,votes;
        for(auto& item:items){
            mass+=item.mass;
            const auto& children=item.node->children;
            if(children.empty())continue;
            if(means.empty()){means.resize(children.size());votes.resize(children.size());}
            if(means.size()!=children.size())throw std::runtime_error("private menu mismatch");
            size_t best=0;
            for(size_t i=0;i<means.size();++i){
                means[i]+=item.mass*children[i]->value;
                if(children[i]->value>children[best]->value)best=i;
            }
            votes[best]+=item.mass;evaluated+=item.mass;
        }
        OptionsAhead result;result.priority=mass;
        if(evaluated<=0.)return result;
        std::vector<size_t> order(means.size());
        std::iota(order.begin(),order.end(),0);
        std::stable_sort(order.begin(),order.end(),[&](size_t a,size_t b){return means[a]>means[b];});
        order.resize(std::min<size_t>(2,order.size()));
        result.actions=order;
        // Prioritize unresolved decisions at common observations. Only decoded full
        // private histories share actions; rankings are aggregated across their boards.
        result.priority*=1.+(1.-*std::max_element(votes.begin(),votes.end())/evaluated);
        return result;
    }
    void fill_menus(Menus& menus,int horizon,double end) {
        std::vector<std::pair<double,Work*>> order;
        for(auto& kv:menus){
            if(now()>=end)return;
            const auto priority=options_ahead(kv.second).priority;
            order.emplace_back(priority,&kv.second);
        }
        std::stable_sort(order.begin(),order.end(),[](auto a,auto b){return a.first>b.first;});
        // Visit one world from each competing observation before spending on duplicates.
        for(size_t i=0;;++i){
            bool any=false;
            for(auto entry:order){
                if(now()>=end)return;
                if(i>=entry.second->size())continue;
                any=true;prepare_node(entry.second->at(i).node,horizon);
            }
            if(!any)return;
        }
    }
    Metrics prepare_move(const Move& move,Hist history,int depth,double budget) {
        Metrics m;const double start=now(),end=start+budget,old=hard_deadline;
        struct Restore{double& x;double old;~Restore(){x=old;}} restore{hard_deadline,old};
        if(follow_turn || depth<0 || depth>2 || budget<0. || budget>.5)
            throw std::runtime_error("invalid preparation fork");
        prepared.clear();
        size_t nfirst=0,nsecond=0;
        if(depth && actual){
            try{
                const auto it=std::find_if(actual->actions.begin(),actual->actions.end(),[&](auto a){return uci(a)==uci(move);});
                if(it==actual->actions.end())throw std::runtime_error("missing sealed action");
                const size_t index=it-actual->actions.begin();
                Work parents;
                for(auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
                    auto& r=g.roots[i];
                    if(r.node->histories[me]==history && !r.node->children.empty() && g.reach*g.chance[i]>0.)
                        parents.push_back({r.node->children.at(index),g.reach*g.chance[i]});
                }
                hard_deadline=start+budget*(depth==1?.45:.20);
                auto next=replies(std::move(parents),hard_deadline);
                nfirst=next.size();
                hard_deadline=depth==1?end:start+budget*.42;
                try{fill_menus(next,1,hard_deadline);}catch(const Deadline&){}
                if(depth==2){
                    hard_deadline=start+budget*.73;Work second_parents;
                    for(auto& kv:next){
                        if(now()>=hard_deadline)break;
                        auto options=options_ahead(kv.second);
                        for(auto& item:kv.second){
                            if(item.node->children.empty())continue;
                            for(size_t k=0;k<options.actions.size();++k){
                                size_t a=options.actions[k];double frac=options.actions.size()==1?1.:(k==0?.65:.35);
                                second_parents.push_back({item.node->children[a],item.mass*frac});
                            }
                        }
                    }
                    auto future=replies(std::move(second_parents),hard_deadline);
                    nsecond=future.size(); hard_deadline=end;
                    fill_menus(future,2,end);
                }
            }catch(const Deadline&){}
        }
        const double elapsed=now()-start;
        remaining_credit=std::max(0.,budget-elapsed);follow_turn=1;
        m.set("depth",depth);m.set("prepareSeconds",elapsed);m.set("remainingCredit",remaining_credit);
        m.set("nextViews",nfirst);m.set("secondViews",nsecond);
        size_t one=0,two=0;for(auto& r:prepared){if(r.horizon==1)++one;else ++two;}
        m.set("oneMenus",one);m.set("twoMenus",two);
        return m;
    }
    void inspect_preparation(Hist current,Metrics& m) {
        if(!follow_turn)return;
        std::unordered_map<const Node*,double> reached;
        double all=0.,mass=0.,seconds=0.;size_t matches=0;
        for(auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
            auto& n=g.roots[i].node;if(n->histories[me]!=current)continue;
            const double w=g.reach*g.chance[i];all+=w;reached[n.get()]+=w;
        }
        for(auto& receipt:prepared){
            if(receipt.horizon!=follow_turn)continue;
            if(auto node=receipt.node.lock()){
                auto found=reached.find(node.get());
                if(found!=reached.end() && found->second>0.){
                    ++matches;mass+=found->second;seconds+=receipt.seconds;
                }
            }
        }
        m.set("prepHorizon",follow_turn);m.set("prepMatched",matches);
        m.set("prepMass",all>0?mass/all:0.);m.set("prepUsedSeconds",seconds);
        m.set("prepOrdinaryGrant",ordinary_grant);
    }
