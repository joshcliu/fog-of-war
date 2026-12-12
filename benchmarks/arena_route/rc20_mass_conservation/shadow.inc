    bool mass_probe=false,mass_child=false;
    Vec mass_expected,mass_prior,mass_before,mass_after;
    std::string mass_roster;
    void shadow_start(Hist history){
        mass_probe=false;mass_child=false;
        const char* target=std::getenv("FOW_MASS_SHADOW_TURN");
        if(!target || roots.empty() || 1+ply(roots[0].node->board)/2!=std::stoi(target))return;
        mass_probe=true;
        std::unordered_map<State,size_t,Hash> copies;
        uint64_t signature=1469598103934665603ULL;
        auto stamp=[&](uint64_t h){signature^=h;signature*=1099511628211ULL;};
        for(const auto& g:groups){
            stamp(g.roots.size());
            for(const auto& r:g.roots){
                stamp(Hash{}(r.node->board));stamp(r.node->histories[0]);stamp(r.node->histories[1]);
                if(r.node->histories[me]==history&&r.mass>0.)++copies[r.node->board];
            }
        }
        mass_roster=std::to_string(signature);
        mass_before.assign(groups.size(),0.);mass_after=mass_before;
        for(size_t i=0;i<groups.size();++i){
            for(auto& r:groups[i].roots){
                if(r.node->histories[me]!=history)continue;
                mass_before[i]=r.mass;
                if(r.mass>0.)mass_after[i]=weight_selected.at(r.node->board).first/double(copies.at(r.node->board));
                break;
            }
        }
        for(Vec* data:{&mass_before,&mass_after}){
            const double sum=std::accumulate(data->begin(),data->end(),0.);
            if(sum>0.)for(auto& x:*data)x/=sum;
        }
        auto f=::fork();
        if(f<0)throw std::runtime_error("shadow process fork failed");
        if(f==0){
            mass_child=true;
            for(auto& eval:evaluators)eval->mass_probe_detach();
            conserve_survivor_mass=true;
        }else{
            int status=0;pid_t waited;
            do{waited=::waitpid(f,&status,0);}while(waited<0&&errno==EINTR);
            if(waited!=f || !WIFEXITED(status) || WEXITSTATUS(status)!=0)
                throw std::runtime_error("mass shadow child failed");
            for(auto& eval:evaluators)eval->shutdown();
        }
    }
    void shadow_verify(Hist history,const Vec& reach,const Vec& likes,const Vec& coverage){
        if(!mass_probe)return;
        std::unordered_map<State,double,Hash> shares;
        for(const auto& group:groups)for(const auto& r:group.roots)
            if(r.node->histories[me]==history&&r.mass>0.)shares[r.node->board]+=r.mass;
        if(mass_child && weighted_now && weight_hybrid){
            for(const auto& s:weight_selected){
                if(std::abs(shares[s.first]-s.second.first)>1e-8*(1.+s.second.first))
                    throw std::runtime_error("corrected raw board mass mismatch");
            }
        }
        mass_expected.clear();mass_prior.clear();
        const double w=weighted_now&&weight_hybrid?prior_weight:0.;
        for(size_t i=0;i<groups.size();++i){
            const double other=prior_reach*reach[i]+prior_like*likes[i]+
              (1.-prior_reach-prior_like-w)*((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size());
            mass_prior.push_back(groups[i].prior);
            mass_expected.push_back(other+w*mass_after[i]);
            const double here=other+w*(mass_child?mass_after[i]:mass_before[i]);
            if(std::abs(groups[i].prior-here)>1e-9)throw std::runtime_error("wired group prior failed independent reconstruction");
        }
    }
    void shadow_note(Metrics& m)const {
        if(!mass_probe)return;
        m.text("massSignature",mass_roster);
        Metrics legal;for(const auto& act:root_actions)legal.set(uci(act),1);
        m.fields["massLegal"]=legal.json();
        m.fields["massPrior"]=array_json(mass_prior);m.fields["massExpected"]=array_json(mass_expected);
    }
