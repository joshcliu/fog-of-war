inline Result preview(const Pool& source,const CompiledView& obs,U previousEnemy,U seed,int mode,
                      const double* weights,double hardEnd) {
    const double start=clockNow(); Result r;
    const size_t population=source.states.size();
    if(!population)return r;
    std::mt19937_64 rng(seed);size_t index=rng()%population,stride=rng()%population;
    while(std::gcd(stride,population)!=1)stride=(stride+1)%population;
    std::map<Family,GroupInfo> cache;
    CompatibleSample keep{maxPreview,seed,{}};
    std::vector<size_t> deferred;
    auto expand=[&](size_t idx){
        ++r.expanded;const State& s=source.states[idx];
        moves(s,s.turn,[&](Move m){
            auto c=apply(s,m);if(!obs.accepts(c,true,!obs.side))return;
            if(!r.accepted)r.first=clockNow()-start;
            ++r.accepted;keep.offer(c);
        });
    };
    while(r.scanned<population && clockNow()<hardEnd){
        std::vector<Entry> entries;entries.reserve(256);
        for(int j=0;j<256 && r.scanned<population;++j){
            if((j%16)==0 && clockNow()>=hardEnd)break;
            size_t src=index;index=(index+stride)%population;++r.scanned;
            auto key=explain(source.states[src],obs,previousEnemy);
            auto it=cache.find(key);
            if(it==cache.end()){
                bool danger=((key.code/16)%2)||((key.code/8)%2);
                double geometric=1./(1.+std::max(0,count(key.left)-1)+std::max(0,count(key.entered)-1));
                it=cache.emplace(key,GroupInfo{mode==2?weights[key.code]:geometric,danger}).first;
            }
            double u=std::max(1e-14,std::generate_canonical<double,53>(rng));
            entries.push_back({src,-std::log(u)/it->second.priority,it->second.danger});
        }
        std::vector<size_t> uniform(entries.size()),order,threat;
        std::iota(uniform.begin(),uniform.end(),0);std::shuffle(uniform.begin(),uniform.end(),rng);order=uniform;
        if(mode){
            std::stable_sort(order.begin(),order.end(),[&](size_t a,size_t b){return entries[a].race<entries[b].race;});
            for(auto j:uniform)if(entries[j].danger)threat.push_back(j);
        }
        std::vector<bool> used(entries.size());
        size_t iu=0,iw=0,it=0;
        auto take=[&](const std::vector<size_t>& q,size_t& cursor){
            while(cursor<q.size()&&used[q[cursor]])++cursor;
            return cursor<q.size()?q[cursor++]:entries.size();
        };
        for(size_t j=0;j<(entries.size()+3)/4 && clockNow()<hardEnd;++j){
            size_t picked=entries.size();
            if(mode && j%4==1)picked=take(threat,it);
            if(mode && j%4>=2)picked=take(order,iw);
            if(picked==entries.size())picked=take(uniform,iu);
            if(picked==entries.size())break;
            used[picked]=true;expand(entries[picked].index);
        }
        for(auto j:uniform)if(!used[j])deferred.push_back(entries[j].index);
    }
    // Revisit deferred entries if the survey covers the population before its timer.
    // The independent canonical updater always processes the entire original pool.
    for(auto j:deferred){if(clockNow()>=hardEnd)break;expand(j);}
    r.families=cache.size();
    for(const auto& entry:keep.kept)r.boards.push_back(entry.board);
    r.seconds=clockNow()-start;return r;
}
}
