    // Called serially during construction, after one complete root expansion.
    // This provisional policy is a leaf-value estimate, not a completed CFR pass.
    void publish_root(const Root& root,Hist history) {
        if(root.node->histories[me]!=history||root.node->board.turn!=me||root.node->children.empty())return;
        const auto& info=*root.node->info;
        if(root_values.empty()){root_actions=info.actions;root_values.assign(root_actions.size(),0.);}
        if(root_actions.size()!=info.actions.size()||root.node->children.size()!=root_actions.size())
            throw std::runtime_error("Incomplete anytime root");
        double mass=root.sampling_mass*root.counter_reach;
        if(!std::isfinite(mass)||mass<0.)throw std::runtime_error("Invalid anytime root weight");
        if(mass==0.)return;
        for(size_t i=0;i<root_values.size();i++){
            if(uci(root_actions[i])!=uci(info.actions[i]))throw std::runtime_error("Anytime root action mismatch");
            double v=root.node->children[i]->value;
            if(!std::isfinite(v))throw std::runtime_error("Invalid anytime root value");
            root_values[i]+=mass*v;
        }
        completed_roots++;
        size_t best=size_t(std::max_element(root_values.begin(),root_values.end())-root_values.begin());
        Vec played(root_values.size());played[best]=1.;
        policy_checkpoint.publish(history,root_actions,played,std::vector<bool>(played.size(),false),
                                  1.,completed_roots,0,"root-evaluation");
    }
    void publish_iteration(Hist history,const std::vector<bool>& stable,bool seen,uint64_t count) {
        policy_checkpoint.publish(history,actual->actions,actual->rm.strategy,
            seen?stable:std::vector<bool>(actual->actions.size(),false),pmax,actual_root_count,count,"solver");
    }
    std::pair<Move,Metrics> solve_anytime(const Pool& belief,Hist history,double seconds,int rounds,
                                        bool parallel,double deadline) {
        if(!reuse_valid)throw std::runtime_error("Unsafe anytime tree was not reset");
        policy_checkpoint.clear(history);root_values.clear();root_actions.clear();completed_roots=0;
        actual_root_count=0;anytime_stopped=false;anytime_stop_phase.clear();
        hard_deadline=deadline;double start=now(),constructed=start;bool construction_done=false;
        auto bi=iterations,be=expansions;std::vector<std::thread> workers;
        stop=false;worker_error=nullptr;
        auto join=[&](){stop=true;for(auto& t:workers)if(t.joinable())t.join();};
        auto interrupted=[&](){reuse_valid=false;anytime_stopped=true;anytime_stop_phase=phase;};
        try {
            construct(belief,history);construction_done=true;constructed=now();phase="solve";step=0;
            double loop_end=std::min(constructed+seconds,deadline),half=constructed+seconds/2;
            int completed=0;std::vector<bool> stable;bool seen=false;
            auto record_support=[&](){
                if(rounds?completed>=rounds/2.:now()>=half){
                    if(!seen){stable.assign(actual->actions.size(),true);seen=true;}
                    for(size_t i=0;i<stable.size();i++)stable[i]=stable[i]&&actual->rm.strategy[i]>0;
                }
            };
            if(parallel&&!rounds){
                for(auto& e:evaluators){
                    auto engine=e.get();auto seed=rng();
                    workers.emplace_back([&,engine,seed](){
                        RNG random(seed);
                        try{while(!stop&&now()<loop_end)expand_once(*engine,random);}
                        catch(const Deadline&){stop=true;}
                        catch(...){std::lock_guard<std::mutex> guard(mutex);worker_error=std::current_exception();stop=true;}
                    });
                }
            }
            while(completed==0||(rounds?completed<rounds:now()<loop_end)){
                {
                    std::lock_guard<std::mutex> guard(mutex);
                    if(worker_error)std::rethrow_exception(worker_error);
                    iteration();completed++;record_support();
                    publish_iteration(history,stable,seen,iterations-bi);
                }
                if(workers.empty()){
                    expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);
                }else std::this_thread::yield();
            }
            join();if(worker_error)std::rethrow_exception(worker_error);
            phase="settle";double settle_end=std::min(now()+seconds*.1,deadline);
            for(int i=0;i<(rounds?10:100000);i++){
                if(now()>=deadline)break;
                iteration();record_support();publish_iteration(history,stable,seen,iterations-bi);
                if(!rounds&&now()>=settle_end)break;
            }
            phase="final-policy";
#ifdef FOW_ANYTIME_TESTS
            if(test_expire_finalization){hard_deadline=now()-1.;check_time(hard_deadline);}
#endif
        }catch(const Deadline&){
            join();if(worker_error)std::rethrow_exception(worker_error);interrupted();
        }catch(...){join();reuse_valid=false;throw;}
        if(!construction_done)constructed=now();
        if(!policy_checkpoint.ready(history))throw Deadline("No complete policy for this history");

        // No tree traversal is needed to choose a move. Draw once, at return,
        // from the immutable last publication; snapshots never perturb RNG.
        const auto& cp=policy_checkpoint;
        Vec played=purified(cp.strategy,cp.stable,cp.pmax==0.);
        size_t choice=cp.pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());
        if(reuse_valid){
            // This value is only for next-turn tree reuse. An incomplete update
            // must not throw away the already selected current-turn policy.
            phase="reuse-bookkeeping";
            try {
                check_time(hard_deadline);WeightedRoots weighted;Vec weights;uint64_t visited=0;
                for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){
                    if((++visited&127)==0)check_time(hard_deadline);
                    if(g.roots[i].node->histories[me]==history){
                        weighted.emplace_back(g.roots[i].node,g.reach*g.chance[i]);weights.push_back(g.reach*g.chance[i]);
                    }
                }
                weights=normalized(std::move(weights));double next_value=0.;
                for(size_t i=0;i<weighted.size();i++)next_value+=weights[i]*value(weighted[i].first,hard_deadline);
                check_time(hard_deadline);previous_value=next_value;
            }catch(const Deadline&){interrupted();}
        }
        Metrics m;m.text("implementation","cpp");
        m.set("positions",belief.states.size());m.set("rootWorlds",cp.roots);m.set("carriedWorlds",carried);
        m.set("offPathWorlds",outside_actual);m.set("freshWorlds",fresh_roots);m.set("infosets",infos.size());
        m.set("iterations",iterations-bi);m.set("expansions",expansions-be);
        m.set("constructionSeconds",constructed-start);m.set("searchSeconds",now()-start);m.set("pmax",cp.pmax);
        m.set("recallEntries",recall.links.size());
        if(king_sampling)m.text("rootSampling","king");
        if(opponent_weights)m.text("rootSampling",unique_model?"model-unique":"opponent-mixture");
        m.flag("anytimeEnabled",true);m.flag("anytimeRescued",anytime_stopped);
        m.flag("searchReuseValid",reuse_valid);m.flag("searchCleanupDeferred",!reuse_valid);
        m.text("anytimeStopPhase",anytime_stop_phase);m.text("anytimePolicyStage",cp.stage);
        m.set("anytimePolicyHistory",cp.history);m.set("anytimePolicyRoots",cp.roots);
        m.set("anytimePolicyIterations",cp.iterations);m.set("anytimePublications",cp.publications);
        m.set("anytimeCompletedRootEvaluations",completed_roots);
        m.fields["anytimeCompletedStrategy"]=array_json(cp.strategy);
        m.set("mixedActions",std::count_if(played.begin(),played.end(),[](double p){return p>0;}));
        Metrics strategy;for(size_t i=0;i<played.size();i++)if(played[i]>0)strategy.set(uci(cp.actions[i]),played[i]);
        m.fields["strategy"]=strategy.json();return {cp.actions.at(choice),m};
    }
    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,
                                 bool parallel=true,double deadline=infinity) {
        if(anytime)return solve_anytime(belief,history,seconds,rounds,parallel,deadline);
        return solve_legacy(belief,history,seconds,rounds,parallel,deadline);
    }
