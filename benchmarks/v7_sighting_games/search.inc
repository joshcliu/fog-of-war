    struct SightingWork {
        int calls=0, pairs=0, probes=0, directed=0, signals=0;
        double coverage=0., difference=0., seconds=0.;
    };
    // Project the retained hypothetical path to what the responding player saw
    // and did. A truncated path is kept separate by its start ply and length.
    std::string defender_prefix(const NodePtr& root,double end) const {
        std::vector<const Trail*> path;
        for(auto p=root->trail.get();p;p=p->previous.get())path.push_back(p);
        if(path.size()<3 && ply(path.back()->position)!=0)return {};
        std::reverse(path.begin(),path.end());
        std::string prefix=std::to_string(ply(path.front()->position));
        for(size_t i=0;i<path.size();++i){
            if(now()>=end)return {};
            const auto& board=path[i]->position;
            if(i && path[i-1]->position.turn!=me){
                const auto& previous=path[i-1]->position;
                std::string own;
                moves(previous,!me,[&](Move m){if(::apply(previous,m)==board)own=uci(m);});
                if(own.empty())return {};
                prefix+="|a"+own;
            }
            prefix+="|o"+observation(board,!me);
        }
        return prefix;
    }

    void investigate_sightings(Evaluator& engine,RNG& random,double end,SightingWork& work) {
        const double start=now();
        struct Timer {double& total; double start; ~Timer(){total+=now()-start;}} timer{work.seconds,start};
        ++work.calls;
        std::array<size_t,2> order{};
        std::array<double,2> prior{};
        WeightedRoots panel;
        {
            std::lock_guard<std::mutex> guard(mutex);
            if(actual->actions.size()<2)return;
            const auto& utility=actual->utilities;
            order[0]=std::max_element(utility.begin(),utility.end())-utility.begin();
            order[1]=order[0]==0?1:0;
            for(size_t a=0;a<utility.size();++a)
                if(a!=order[0] && utility[a]>utility[order[1]])order[1]=a;
            if(utility[order[0]]-utility[order[1]]>.12)return;
            const auto& strategy=actual->rm.strategy;
            double total=strategy[order[0]]+strategy[order[1]];
            prior[0]=total>0?.125+.75*strategy[order[0]]/total:.5;
            prior[1]=1.-prior[0];
            for(const auto& g:groups)for(size_t j=0;j<g.roots.size();++j){
                auto node=g.roots[j].node;
                double mass=g.reach*g.chance[j];
                if(node->info==actual && mass>0.)panel.emplace_back(node,mass);
            }
        }
        if(panel.empty())return;
        double total=0.;
        for(const auto& r:panel)total+=r.second;
        for(auto& r:panel)r.second/=total;
        if(panel.size()>12){
            WeightedRoots sampled;
            double slot=std::generate_canonical<double,53>(random)/12.,cum=panel[0].second;
            size_t idx=0;
            for(int j=0;j<12;++j,slot+=1./12.){
                while(idx+1<panel.size() && slot>=cum)cum+=panel[++idx].second;
                if(!sampled.empty() && sampled.back().first==panel[idx].first)sampled.back().second+=1./12.;
                else sampled.emplace_back(panel[idx].first,1./12.);
            }
            panel.swap(sampled);
        }
        // Avoid favoring the first retained root if time expires during paired probing.
        std::shuffle(panel.begin(),panel.end(),random);
        const double collectEnd=start+.60*(end-start);
        std::vector<SightingRow> rows;
        std::vector<NodePtr> replies;
        for(const auto& [root,mass]:panel){
            if(stop || now()>=collectEnd)break;
            const auto prefix=defender_prefix(root,collectEnd);
            if(prefix.empty())continue;
            std::array<NodePtr,2> pair{root->children.at(order[0]),root->children.at(order[1])};
            if(pair[0]->terminal || pair[1]->terminal)continue;
            for(const auto& reply:pair){
                if(stop || now()>=collectEnd)break;
                work.probes+=expand(reply,engine);
            }
            std::lock_guard<std::mutex> guard(mutex);
            if(pair[0]->children.empty() || pair[1]->children.empty())continue;
            for(size_t a=0;a<2;++a){
                const auto& node=pair[a];
                SightingRow r{a,prefix,"",observation(node->board,!me),mass*prior[a],{}};
                for(size_t b=0;b<node->children.size();++b){
                    r.menu+=uci(node->info->actions[b])+",";
                    // Node value is the native first evaluation, in our perspective.
                    r.replyValues.push_back((1.-node->children[b]->value)*.5);
                }
                rows.push_back(std::move(r));replies.push_back(node);
            }
            work.coverage+=mass;++work.pairs;
        }
        const auto advice=price_sightings(rows);
        double cost[2]={};
        std::vector<size_t> priority(rows.size());
        std::iota(priority.begin(),priority.end(),0);
        for(size_t i:priority)cost[rows[i].candidate]+=rows[i].mass*advice[i].delta/prior[rows[i].candidate];
        work.difference=cost[0]-cost[1];
        if(std::abs(work.difference)<1e-7 || stop || now()>=end)return;
        ++work.signals;
        std::stable_sort(priority.begin(),priority.end(),[&](size_t i,size_t j){
            return rows[i].mass*std::abs(advice[i].delta)>rows[j].mass*std::abs(advice[j].delta);
        });
        for(auto i:priority){
            if(std::abs(advice[i].delta)<1e-10 || stop || now()>=end)break;
            // Test both credible moves on the same world. The priced move gets
            // its informed and common reply tested; its sibling gets its best static reply.
            auto other=i^size_t(1);
            const auto& values=rows[other].replyValues;
            size_t best=std::max_element(values.begin(),values.end())-values.begin();
            for(auto [row,b]:{std::make_pair(i,advice[i].after),std::make_pair(other,best),
                              std::make_pair(i,advice[i].before)}){
                if(stop || now()>=end)return;
                work.directed+=expand(replies[row]->children.at(b),engine);
            }
        }
    }
