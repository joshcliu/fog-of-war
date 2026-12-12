        const uint64_t ordinaryUpdates=iterations-bi;
        const bool topupEnabled=std::getenv("FOGITOS_RC4_SOLVER_TOPUP") &&
                                std::string(std::getenv("FOGITOS_RC4_SOLVER_TOPUP"))=="1";
        const size_t ordinaryChoice=choice;
        const double startExtra=now();
        const double budget=topupEnabled && parallel && !rounds && actual->actions.size()>1
            ?std::clamp((deadline-startExtra-20.)/10.,0.,4.):0.;
        uint64_t extra=0;
        bool interrupted=false;
        if(budget>0.){
            // Change solver state on the fully published tree only. The ordinary policy,
            // move and previously computed carry value are already available as a fallback.
            const double nativeDeadline=hard_deadline;
            hard_deadline=nativeDeadline-2.;
            double lastPass=lastOrdinaryPass;
            double nextPublish=startExtra;
            auto publish=[&](){
                played=purified(actual->rm.strategy,stable,pmax==0.);
                RNG coupled=*commitRng;
                choice=pmax==0.?draw(played,coupled):size_t(std::max_element(played.begin(),played.end())-played.begin());
                rng=coupled;
            };
            try{
                while(now()+lastPass<startExtra+budget){
                    const double t=now();
                    iteration();
                    ++extra;
                    record_support();
                    lastPass=now()-t;
                    if(t>=nextPublish){
                        publish();
                        nextPublish=t+.05;
                    }
                }
                if(extra){
                    publish();
                    double v=0.,mass=0.;
                    for(const auto& group:groups)for(size_t i=0;i<group.roots.size();++i){
                        const auto& node=group.roots[i].node;
                        if(node->histories[me]!=history)continue;
                        const double w=group.reach*group.chance[i];
                        v+=w*value(node,hard_deadline);mass+=w;
                    }
                    if(mass>0.)previous_value=v/mass;
                }
            }catch(const Deadline&){
                // Keep the last complete policy. No expansion, observation, root or
                // evaluation is removed. Refresh reach metadata for the carried tree.
                interrupted=true;
                update_reaches();
            }
            hard_deadline=nativeDeadline;
        }
        if(topupEnabled){
            m.set("ordinaryUpdates",ordinaryUpdates);m.set("extraUpdates",extra);
            m.set("topupBudget",budget);m.set("topupSeconds",budget>0.?now()-startExtra:0.);
            if(choice!=ordinaryChoice && m.fields.count("freshRootsWithChosenReply")){
                size_t covered=0;
                for(const auto& root:roots){
                    if(root.fresh && !root.node->children.empty())
                        covered+=!root.node->children.at(choice)->children.empty();
                }
                m.set("freshRootsWithChosenReply",covered);
            }
            m.text("ordinaryChoice",uci(actual->actions.at(ordinaryChoice)));
            m.flag("topupInterrupted",interrupted);m.set("iterations",iterations-bi);
            m.set("searchSeconds",now()-start);m.set("pmax",pmax);
            m.set("mixedActions",std::count_if(played.begin(),played.end(),[](double p){return p>0.;}));
            Metrics policy;
            for(size_t i=0;i<played.size();++i)if(played[i]>0.)policy.set(uci(actual->actions[i]),played[i]);
            m.fields["strategy"]=policy.json();
        }
