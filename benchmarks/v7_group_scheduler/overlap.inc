                    // The exact updater alone writes the canonical Pool. Search reads a separate
                    // Pool of current verified children. Join before touching canonical state again.
                    if(groupMode>=0 && !prefix && !empty && &v==&views.back() && bot->belief.started
                       && !bot->belief.pending && bot->belief.states.size()>=65536 && bank>=8.
                       && deadline-now()>.40 && groupPriorView.size()==64){
                        CompiledView evidence(v.c_str(),side);
                        U previous=Evidence(groupPriorView.c_str(),side).colors[!side];
                        auto sample=group_preview::preview(bot->belief,evidence,previous,opt.seed^
                            (U(seq)*0x9e3779b97f4a7c15ULL),groupMode,groupWeights,std::min(deadline-.2,now()+.012));
                        previewCount=sample.boards.size();groupSecs=sample.seconds;familyCount=sample.families;
                        if(previewCount>=32 && deadline-now()>.30){
                            Pool temporary(side,opt.capacity);temporary.states.swap(sample.boards);temporary.started=true;
                            bot->history=bot->recall.append(bot->history,"o:"+v);
                            auto over=bot->belief.overflow_updates;
                            auto exact=std::async(std::launch::async,[&belief=bot->belief,&v](){
                                auto start=group_preview::clockNow();
                                int rc=fb_observe(&belief,v.c_str(),0.);
                                return std::make_pair(rc,group_preview::clockNow()-start);
                            });
                            auto secondaryStart=now();
                            try{
                                bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;
                                bot->search->previewRoots=true;
                                auto found=bot->search->solve(temporary,bot->history,
                                    std::min(1.,std::max(.01,(bank-(now()-started)-.5)/2)),
                                    opt.rounds,!opt.rounds,deadline);
                                choice=uci(found.first);m=std::move(found.second);earlyPolicy=true;
                            }catch(const Deadline&){bot->reset_search();}
                            bot->search->previewRoots=false;
                            earlySearchSeconds=now()-secondaryStart;
                            auto state=exact.get();exactSeconds=state.second;
                            if(state.first)throw std::runtime_error("Verified child disagrees with canonical update: "+bot->belief.error);
                            if(bot->belief.overflow_updates!=over)bot->spare->snapshot(bot->belief);
                            bot->peak=std::max(bot->peak,bot->belief.states.size());
                            groupPriorView=v;
                            continue;
                        }
                    }
                    groupPriorView=v;
