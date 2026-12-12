        const bool midturn=allocation_lab::armed;
        allocation_lab::armed=false;
        uint64_t directed_completed=0, directed_attempts=0;
        std::string allocation_mode="off",target_move;
        int prefix_rounds=0;
        double prefix_elapsed=0.,slice_seconds=0.,resume_left=0.;
        if(midturn){
            const bool timed=parallel && !rounds;
            const double fraction=.6;
            const int boundary_round=std::max(1,int(rounds*fraction));
            std::vector<RNG> worker_random;
            std::vector<int> worker_side(evaluators.size(),me);
            if(timed)for(size_t i=0;i<evaluators.size();i++)worker_random.emplace_back(rng());
            // State for each expander lives on the solving thread's stack, including
            // its alternating player and random stream. No new seed on restart.
            auto phase_run=[&](double end,int target_round,bool concurrent){
                stop=false;
                std::vector<std::thread> active;
                auto join_all=[&](){stop=true;for(auto& t:active)if(t.joinable())t.join();};
                try{
                    if(concurrent)for(size_t i=0;i<evaluators.size();i++){
                        active.emplace_back([&,i,end](){
                            try{
                                while(!stop && now()<end){
                                    auto side=bool(worker_side[i]);
                                    worker_attempts[i][side==me?0:1]++;
                                    expand_once(*evaluators[i],worker_random[i],side);
                                    worker_side[i]=!side;
                                }
                            }catch(const Deadline&){stop=true;}
                            catch(...){std::lock_guard<std::mutex> guard(mutex);worker_error=std::current_exception();stop=true;}
                        });
                    }
                    while(!stop && (target_round>=0?completed<target_round:now()<end)){
                        {
                            std::lock_guard<std::mutex> guard(mutex);
                            if(worker_error)std::rethrow_exception(worker_error);
                            try{iteration();}catch(const Deadline&){break;}
                            ++completed;record_support();
                        }
                        if(!concurrent){
                            expand_once(*evaluators.front(),rng);
                            expand_once(*evaluators.back(),rng);
                        }else std::this_thread::yield();
                    }
                    join_all();
                    if(worker_error)std::rethrow_exception(worker_error);
                }catch(...){join_all();throw;}
            };
            phase_run(std::min(loop_end,constructed+seconds*fraction),timed?-1:boundary_round,timed);
            prefix_rounds=completed;const double parked_at=now();
            prefix_elapsed=parked_at-constructed;resume_left=loop_end-parked_at;
            for(auto& e:evaluators)e->shutdown();
            std::ostringstream stamp;
            stamp<<lab_tree_digest()<<':'<<completed<<':'<<seen<<':';
            for(bool s:stable)stamp<<int(s);
            for(size_t i=0;i<worker_random.size();++i){
                auto peek=worker_random[i];stamp<<':'<<peek()<<':'<<worker_side[i]<<':'<<worker_attempts[i][0]<<':'<<worker_attempts[i][1];
            }
            allocation_mode=allocation_lab::parked(stamp.str());
            for(auto& e:evaluators)e->restart(now()+10.);
            double resumed=now(),paused=resumed-parked_at;
            // Exclude only deliberate lab suspension, transport and UCI restart.
            start+=paused;constructed+=paused;half+=paused;deadline+=paused;hard_deadline=deadline;loop_end+=paused;
            if(allocation_mode!="native" && allocation_mode!="leader" && allocation_mode!="challenger" &&
               allocation_mode!="fixed-tail")throw std::runtime_error("unknown allocation");
            if((allocation_mode=="leader" || allocation_mode=="challenger") && actual->actions.size()>=2){
                size_t leader=0;
                auto better=[&](const Vec& score,size_t a,size_t b){
                    return score[a]>score[b] || (score[a]==score[b] && uci(actual->actions[a])<uci(actual->actions[b]));
                };
                for(size_t i=1;i<actual->actions.size();i++)if(better(actual->rm.strategy,i,leader))leader=i;
                size_t alternative=leader==0?1:0;
                for(size_t i=0;i<actual->actions.size();i++)
                    if(i!=leader && better(actual->utilities,i,alternative))alternative=i;
                target_index=allocation_mode=="leader"?leader:alternative;
                target_move=uci(actual->actions[target_index]);
                // Draw using the existing conditional reach mass of the actor's roots,
                // preserving distinct private histories even for transposed boards.
                std::vector<double> mass;
                for(const auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
                    auto& n=g.roots[i].node;
                    if(n->histories[me]!=history || n->info!=actual || n->children.size()!=actual->actions.size())continue;
                    double weight=g.reach*g.chance[i];
                    if(weight>0){target_roots.push_back(n);mass.push_back(weight);}
                }
                target_draw=std::discrete_distribution<size_t>(mass.begin(),mass.end());
            }
            const int slice_round=std::min(rounds,boundary_round+std::max(1,rounds/5));
            target_until=std::min(loop_end,constructed+seconds*.8);
            slice_seconds=std::max(0.,target_until-resumed);
            target_started=target_finished=0;
            if(!timed && !target_roots.empty()){
                target_until=infinity;
                phase_run(deadline,slice_round,false);
                target_until=0.;
            }
            if(allocation_mode=="fixed-tail" && timed){
                // Deterministic suffix validates a genuinely concurrent common prefix.
                phase_run(deadline,completed+8,false);
            }else phase_run(loop_end,timed?-1:rounds,timed);
            directed_completed=target_finished;directed_attempts=target_started;
            target_roots.clear();target_until=0.;
        }else
