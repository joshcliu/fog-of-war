        // Fixed-work research probe only. Call with the tree locked between solver passes.
        std::vector<Vec> before;
        std::array<Vec,3> gaps;
        Vec boundary_mass;
        size_t leader = 0, challenger = 0;
        std::string leader_move, challenger_move;
        double root_probe_seconds = 0., omitted_mass = 0.;
        auto capture_revision = [&](int pass) {
            if (rounds != 32 || (pass != 4 && pass != 8 && pass != 32) || actual->actions.size()<2) return;
            const double began=now();
            if(pass==8){
                auto better=[&](const Vec& v,size_t a,size_t b){
                    return v[a]>v[b] || (v[a]==v[b] && uci(actual->actions[a])<uci(actual->actions[b]));
                };
                for(size_t i=1;i<actual->actions.size();++i)
                    if(better(actual->rm.strategy,i,leader))leader=i;
                challenger=leader==0?1:0;
                for(size_t i=0;i<actual->actions.size();++i)
                    if(i!=leader && better(actual->utilities,i,challenger))challenger=i;
                leader_move=uci(actual->actions[leader]); challenger_move=uci(actual->actions[challenger]);
            }
            size_t ix=0;
            for(const auto& group:groups)for(size_t i=0;i<group.roots.size();++i){
                const auto& n=group.roots[i].node;
                if(n->histories[me]!=history)continue;
                if(n->info!=actual || n->children.size()!=actual->actions.size()){
                    if(pass==8)omitted_mass+=group.reach*group.chance[i];
                    continue;
                }
                if(pass==4){
                    Vec v;
                    for(const auto& c:n->children)v.push_back(value(c,hard_deadline));
                    before.push_back(std::move(v));
                }else{
                    if(ix>=before.size())throw std::runtime_error("Root layout changed during solve");
                    if(pass==8){
                        gaps[0].push_back(before[ix][challenger]-before[ix][leader]);
                        boundary_mass.push_back(group.reach*group.chance[i]);
                    }
                    gaps[pass==8?1:2].push_back(value(n->children[challenger],hard_deadline)
                                                 -value(n->children[leader],hard_deadline));
                }
                ++ix;
            }
            if(pass!=4 && ix!=before.size())throw std::runtime_error("Missing fixed root");
            root_probe_seconds+=now()-began;
        };
