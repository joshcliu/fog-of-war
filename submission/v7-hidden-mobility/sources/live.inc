    PlacementClient* sampler_client=nullptr;
    bool tactical_enabled=false;
    int sample_candidates=0, sample_swaps=0;
    double sample_seconds=0.;
    bool sample_expired=false;

    template<class Accept>
    std::vector<SampledState> learned_draw(const Pool& belief,size_t wanted,Accept accept){
        const double start=now();
        struct Timer { double start; double& seconds; ~Timer(){seconds=now()-start;} } timer{start,sample_seconds};
        auto indices=sample_indices(belief.states.size(),512,rng,accept);
        const size_t n=indices.size(),k=std::min(wanted,n);
        auto ordinary_fallback=[&](){
            std::vector<SampledState> result;
            for(size_t j=0;j<k;++j)result.push_back({indices[j],1.});
            return result;
        };
        if(k==0 || n<=k)return ordinary_fallback();
        double end=std::min(hard_deadline-.025,start+.12);
        auto check=[&](){if(now()>=end)throw PriorTimeout{};};
        try{
            check();
            std::vector<Placement> keys;
            for(auto idx:indices)keys.push_back(enemy_placement(belief.states[idx],me));
            auto logits=sampler_client->evaluate(keys,end);
            const double high=*std::max_element(logits.begin(),logits.end());
            for(auto& z:logits)z=std::exp(z-high);
            auto mass=normalized(std::move(logits));
            tactical32::Catalog cat;
            cat.weight=mass;
            std::vector<std::pair<double,int>> priorities;
            std::map<std::string,int> sig_id,action_id;
            for(size_t j=0;j<n;++j){
                if((j%16)==0)check();
                auto& p=cat.weight[j];p=.25/n+.75*p;
                auto u=std::max(std::numeric_limits<double>::min(),std::generate_canonical<double,53>(rng));
                priorities.emplace_back(std::log(p)-std::log(-std::log(u)),int(j));
                auto& s=belief.states[indices[j]];
                U king=s.pieces[5]&s.colors[!me];
                if(!king)throw std::logic_error("compatible board missing enemy king");
                cat.kings.push_back(__builtin_ctzll(king));cat.edges.emplace_back();
                moves(s,me,[&](Move own){
                    auto next=apply(s,own);U our=next.pieces[5]&next.colors[me];
                    if(!our||!(next.pieces[5]&next.colors[!me]))return;
                    int target=__builtin_ctzll(our);
                    if(!attacked(next,target,!me))return;
                    auto a=uci(own);
                    int ai=action_id.emplace(a,int(action_id.size())).first->second;
                    moves(next,!me,[&](Move reply){if(reply.to==target){
                        auto entry=sig_id.emplace(a+"."+uci(reply),int(sig_id.size()));
                        if(entry.second)cat.action.push_back(ai);
                        cat.edges.back().push_back(entry.first->second);
                    }});
                });
                std::sort(cat.edges.back().begin(),cat.edges.back().end());
            }
            check();
            std::partial_sort(priorities.begin(),priorities.begin()+k,priorities.end(),std::greater<>());
            std::vector<int> picked;
            for(size_t i=0;i<k;++i)picked.push_back(priorities[i].second);
            int exchanges=tactical_enabled?tactical32::improve(cat,picked):0;
            // Allocate each candidate's mass to the nearest represented pattern.
            // Priority goes to its king square, then to the exact-reply symmetric difference.
            std::vector<double> projected(k);
            for(size_t j=0;j<n;++j){
                if((j%16)==0)check();
                std::pair<int,size_t> best{2,SIZE_MAX};std::vector<size_t> ties;
                for(size_t i=0;i<k;++i){
                    auto dest=picked[i];auto& a=cat.edges[j];auto& b=cat.edges[dest];
                    size_t v=0,w=0,common=0;
                    while(v<a.size() && w<b.size()){
                        if(a[v]==b[w]){++v;++w;++common;}else if(a[v]<b[w])++v;else ++w;
                    }
                    std::pair<int,size_t> score{int(cat.kings[j]!=cat.kings[dest]),a.size()+b.size()-2*common};
                    if(score<best){best=score;ties.clear();}
                    if(score==best)ties.push_back(i);
                }
                double den=0.;for(auto i:ties)den+=cat.weight[picked[i]];
                for(auto i:ties)projected[i]+=cat.weight[j]*cat.weight[picked[i]]/den;
            }
            check();
            std::vector<SampledState> result;
            for(size_t i=0;i<k;++i)result.push_back({indices[picked[i]],projected[i]*k});
            sample_candidates=int(n);sample_swaps=exchanges;
            return result;
        }catch(const PriorTimeout&){
            sample_expired=true;return ordinary_fallback();
        }
    }
