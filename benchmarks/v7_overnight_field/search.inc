    // Fresh boards may refute a choice selected on a small set of search roots.
    // Each independent panel plays one reply per defender view and legal menu.
    struct PanelRow { size_t action; std::string key; Vec reply; };
    static double panel_margin(const std::vector<PanelRow>& rows,size_t count) {
        std::map<std::pair<size_t,std::string>,Vec> sums;
        for(const auto& row:rows){
            auto& v=sums[{row.action,row.key}];
            if(v.empty())v.assign(row.reply.size(),0.);
            for(size_t b=0;b<v.size();++b)v[b]+=row.reply[b];
        }
        double result[2]={};
        for(const auto& entry:sums)
            result[entry.first.first]+=*std::min_element(entry.second.begin(),entry.second.end());
        return (result[1]-result[0])/count;
    }

    size_t verify_final(const Pool& belief,size_t final,size_t alt,double end,Metrics& m) {
        if(final==alt || belief.states.size()<16)return final;
        std::unordered_set<State,Hash> used;
        for(const auto& r:roots)used.insert(r.node->board);
        RNG picker=rng; // Independent stream, no change to the normal sequence.
        picker.discard(17);
        std::uniform_int_distribution<size_t> pick(0,belief.states.size()-1);
        int counts[2]={};double margins[2]={};
        size_t draws=0;
        std::vector<PanelRow> panels[2];
        for(;draws<256 && counts[1]<8 && now()+.012<end;++draws){
            const State& board=belief.states[pick(picker)];
            if(!used.insert(board).second)continue;
            const size_t group=(counts[0]+counts[1])%2;
            std::vector<PanelRow> pair;
            for(size_t a=0;a<2;++a){
                const State child=::apply(board,actual->actions[a?alt:final]);
                const auto term=terminal(child);
                if(term){pair.push_back({a,"terminal",{*term*(me?1.:-1.)}});continue;}
                if(now()+.006>=end)break;
                auto menu=actions(child);
                std::vector<State> leaves;std::string key=observation(child,!me)+":";
                for(auto move:menu){leaves.push_back(::apply(child,move));key+=uci(move)+",";}
                auto vals=evaluators.front()->children(child,menu,leaves,hard_deadline);
                if(!me)for(auto& v:vals)v=-v;
                pair.push_back({a,std::move(key),std::move(vals)});
            }
            if(pair.size()!=2)break;
            for(auto& r:pair)panels[group].push_back(std::move(r));
            ++counts[group];
        }
        m.set("verificationBoards",counts[0]+counts[1]);
        if(counts[0]!=8 || counts[1]!=8)return final;
        for(size_t i=0;i<2;++i)margins[i]=panel_margin(panels[i],8);
        m.set("verifyMarginA",margins[0]);m.set("verifyMarginB",margins[1]);
        m.flag("verifyComplete",true);
        return std::min(margins[0],margins[1])>.08?alt:final;
    }

    std::vector<std::weak_ptr<Node>> prepaid;
    void measure_reuse(const WeightedRoots& current,Metrics& m) {
        std::set<const Node*> reached;
        for(const auto& [n,mass]:current)if(mass>0)reached.insert(n.get());
        int hits=0;
        for(const auto& w:prepaid)if(auto n=w.lock())hits+=reached.count(n.get());
        m.set("preparedRootsReused",hits);prepaid.clear();
    }

    void prepare_conditionals(const WeightedRoots& current,size_t choice,double end,Metrics& m) {
        // Work after sealing today's move. Keep native tree nodes for the next solve.
        const double start=now(),collect=start+.55*(end-start);
        WeightedRoots parents;
        for(const auto& [n,mass]:current)
            if(n->info==actual && mass>0)parents.emplace_back(n->children.at(choice),mass);
        auto by_mass=[](const auto& a,const auto& b){return a.second>b.second;};
        std::stable_sort(parents.begin(),parents.end(),by_mass);
        std::vector<std::pair<NodePtr,double>> contingencies;
        for(auto& [reply,mass]:parents){
            if(now()>=start+.2*(end-start))break;
            if(reply->terminal)continue;
            expand(reply,*evaluators.front());
            for(size_t j=0;j<reply->children.size();++j){
                auto n=reply->children[j];
                if(!n->terminal)contingencies.emplace_back(n,mass*(.9*reply->info->rm.strategy[j]+.1/reply->children.size()));
            }
        }
        std::stable_sort(contingencies.begin(),contingencies.end(),by_mass);
        std::vector<SightingRow> rows;
        for(const auto& [n,mass]:contingencies){
            if(now()>=collect || rows.size()==64)break;
            expand(n,*evaluators.front());
            std::string menu;Vec values;
            for(size_t j=0;j<n->children.size();++j){
                menu+=uci(n->info->actions[j])+",";
                values.push_back(n->children[j]->initial_value);
            }
            // Our history before the sealed action is common to all these roots.
            // The whole post-action observation sequence is known on the next turn.
            rows.push_back({0,"",std::move(menu),std::to_string(n->histories[me]),mass,std::move(values)});
        }
        auto advice=price_sightings(rows);
        std::vector<size_t> order(rows.size());std::iota(order.begin(),order.end(),0);
        std::stable_sort(order.begin(),order.end(),[&](size_t a,size_t b){
            return rows[a].mass*std::abs(advice[a].delta)>rows[b].mass*std::abs(advice[b].delta);
        });
        std::set<const Node*> marked;
        size_t edges=0;
        for(auto i:order){
            if(now()>=end || std::abs(advice[i].delta)<1e-7)break;
            auto node=contingencies[i].first;
            for(auto b:{advice[i].after,advice[i].before}){
                if(now()>=end)break;
                if(expand(node->children.at(b),*evaluators.front())){
                    ++edges;
                    if(marked.insert(node.get()).second)prepaid.push_back(node);
                }
            }
        }
        m.set("conditionalRows",rows.size());m.set("conditionalEdges",edges);
    }
