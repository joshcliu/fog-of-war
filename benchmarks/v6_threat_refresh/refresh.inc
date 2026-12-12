    struct Refresh {
        size_t sampled=0, added=0;
        bool triggered=false, timed_out=false;
        double seconds=0., discrepancy=0.;
        std::string exposed, safer;
    } refresh;

    bool loses_king(const State& board,Move move) const {
        auto after=::apply(board,move);
        return (after.pieces[5]&after.colors[!me]) && !survived(after,me);
    }

    void challenge(const Pool& pool,Hist history,const std::vector<Root>& carried_roots,
                   const std::unordered_set<State,Hash>& represented,size_t matching,
                   std::vector<SampledState>& picked) {
        if(matching<min_worlds || pool.states.size()<512 || !picked.empty())return;
        double start=now(), end=std::min(hard_deadline-.025,start+.050);
        if(end<=start)return;
        // Independent per-position randomness; an inactive probe must leave the solver RNG untouched.
        RNG independent(Hash{}(pool.states.front()) ^ uint64_t(pool.states.size()) ^
                        (uint64_t(generation)*0x9e3779b97f4a7c15ULL));
        const auto menu=actions(pool.states.front());
        if(menu.size()<2)return;
        auto candidates=sample_indices(pool.states.size(),512,independent);
        auto paths=sample_indices(carried_roots.size(),std::min(size_t(256),matching),independent,
                     [&](size_t i){return carried_roots[i].node->histories[me]==history;});
        std::vector<std::array<int,3>> losses(menu.size(),{0,0,0});
        auto count=[&](size_t row,const State& s) {
            for(size_t a=0;a<menu.size();++a)losses[a][row]+=loses_king(s,menu[a]);
        };
        for(size_t i=0;i<candidates.size();++i){
            if((i&7)==0 && now()>=end){refresh.timed_out=true;break;}
            count(i%2,pool.states[candidates[i]]);
            if(i<paths.size())count(2,carried_roots[paths[i]].node->board);
        }
        if(!refresh.timed_out){
            refresh.sampled=512;
            int best=256;
            for(auto r:losses)best=std::min(best,r[2]);
            // Search saw A as close to its safest move. Both survey halves agree
            // B is safer than A by at least 6 points, and the A-B gap shifted by 8 points.
            for(size_t a=0;a<menu.size();++a)if(losses[a][2]<=best+8)
                for(size_t b=0;b<menu.size();++b){
                    int panel=std::min(losses[a][0]-losses[b][0],losses[a][1]-losses[b][1]);
                    double gap=(panel-(losses[a][2]-losses[b][2]))/256.;
                    if(panel>=16 && gap>=.08 && gap>refresh.discrepancy){
                        refresh.triggered=true;refresh.discrepancy=gap;
                        refresh.exposed=uci(menu[a]);refresh.safer=uci(menu[b]);
                    }
                }
            if(refresh.triggered){
                // Draw an independent uniform batch, rather than using trigger-enriched boards.
                auto indices=sample_indices(pool.states.size(),std::min(size_t(1024),pool.states.size()),independent);
                for(auto i:indices)if(!represented.count(pool.states[i])){
                    picked.push_back({i,1.});
                    if(picked.size()==128)break;
                }
                refresh.added=picked.size();
            }
        }
        refresh.seconds=now()-start;
    }
