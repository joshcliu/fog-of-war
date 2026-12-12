    // Called out of band, after a normal solve. No referee position enters the actor.
    Metrics audit_private(const Pool& pool,Hist h) {
        const auto menu=actions(pool.states.front());
        Vec full(menu.size()),sample(menu.size()),paths(menu.size()),distinct(menu.size()),weighted(menu.size()),native(menu.size());
        RNG probe(452734912);
        auto subset=sample_indices(pool.states.size(),std::min(size_t(256),pool.states.size()),probe);
        std::array<size_t,64> full_rook{}, sample_rook{}, path_rook{};
        std::array<double,64> reach_rook{};
        auto rooks=[&](auto& counters,const State& s,double w){
            U squares=s.pieces[3]&s.colors[!me];
            while(squares){int sq=__builtin_ctzll(squares);counters[sq]+=w;squares&=squares-1;}
        };
        for(const auto& s:pool.states){
            rooks(full_rook,s,1);
            for(size_t a=0;a<menu.size();++a)full[a]+=loses_king(s,menu[a]);
        }
        for(auto i:subset){
            const auto& s=pool.states[i];rooks(sample_rook,s,1);
            for(size_t a=0;a<menu.size();++a)sample[a]+=loses_king(s,menu[a]);
        }
        std::unordered_set<State,Hash> unique;
        double mass=0;size_t count=0;
        for(const auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
            const auto& node=g.roots[i].node;
            if(node->histories[me]!=h)continue;
            auto& s=node->board;bool first=unique.insert(s).second;
            double w=g.reach*g.chance[i];mass+=w;++count;
            rooks(path_rook,s,1);rooks(reach_rook,s,w);
            for(size_t a=0;a<menu.size();++a){
                if(uci(node->info->actions.at(a))!=uci(menu[a]))throw std::logic_error("wrong root menu");
                bool loss=loses_king(s,menu[a]);
                paths[a]+=loss;distinct[a]+=first&&loss;weighted[a]+=w*loss;
                native[a]+=w*value(node->children.at(a));
            }
        }
        Metrics result,moves,rook;
        for(size_t a=0;a<menu.size();++a){
            Metrics row;
            row.set("full",full[a]);row.set("sample",sample[a]);row.set("path",paths[a]);
            row.set("distinct",distinct[a]);row.set("reachMass",weighted[a]);row.set("utilityMass",native[a]);
            moves.fields[uci(menu[a])]=row.json();
        }
        for(int sq=0;sq<64;++sq)if(full_rook[sq]||path_rook[sq]){
            Metrics row;row.set("full",full_rook[sq]);row.set("sample",sample_rook[sq]);row.set("path",path_rook[sq]);
            row.set("reachMass",reach_rook[sq]);rook.fields[std::to_string(sq)]=row.json();
        }
        result.set("full",pool.states.size());result.set("sample",subset.size());result.set("path",count);
        result.set("distinct",unique.size());result.set("reachMass",mass);result.fields["actions"]=moves.json();
        result.fields["opponentRooks"]=rook.json();return result;
    }
