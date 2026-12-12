                const auto started=now();
                const bool target=enrolled.empty()||enrolled.count(seq);
                const int rounds=prefix?4:opt.rounds;
                std::future<EarlyResult> running;
                bool attempted=false, launch_failed=false;
                for(const auto& v:views){
                    bot->spare->record(false,v);
                    bot->history=bot->recall.append(bot->history,"o:"+v);
                    if(empty)continue;
                    WitnessProbe probe;
                    const bool enabled=overlap && target && &v==&views.back()
                        && bot->belief.states.size()>=4096 && !bot->search->groups.empty()
                        && deadline-now()>2.5;
                    if(enabled){
                        probe.on_first=[&](const State& board){
                            try{
                                running=std::async(std::launch::async,solve_if_covered,
                                    std::ref(*bot->search),board,side,bot->history,deadline,1.,rounds);
                                attempted=true;
#ifdef FOW_DEADLINE_FIXTURE
                                const char* hold=std::getenv("FOW_HOLD_ENDPOINT");
                                if(hold && std::to_string(seq)==hold){
                                    // Stop inside native enumeration, before committing either pool.
                                    running.wait();
                                    std::this_thread::sleep_for(std::chrono::duration<double>(
                                        std::max(0.,deadline-now()+.15)));
                                }
#endif
                            }catch(const std::system_error&){launch_failed=true;}
                        };
                    }
                    const auto over=bot->belief.overflow_updates;
                    if(fb_observe(&bot->belief,v.c_str(),0.,enabled?&probe:nullptr)){
                        if(bot->belief.error!="empty")throw std::runtime_error(bot->belief.error);
                        empty=true;bot->belief.states.clear();
                    }else if(bot->belief.overflow_updates!=over)bot->spare->snapshot(bot->belief);
                    bot->peak=std::max(bot->peak,bot->belief.states.size());
                }
                const double filter_end=now();
                EarlyResult early;
                if(running.valid())early=running.get();
                if(early.covered && (empty || early.history!=bot->history ||
                    early.depth!=ply(bot->belief.states.front()) || (!early.interrupted &&
                    (early.generation+1!=bot->search->generation || bot->search->fresh_roots!=0))))
                    throw std::logic_error("invalid early solve certificate");
                if(early.interrupted)bot->reset_search();
                if(empty && !bot->spare->anchor.states.empty() && now()<deadline){
                    if(bot->spare->restore(bot->belief,deadline-now())){
                        empty=false;auto gen=bot->search->generation;bot->reset_search();bot->search->generation=gen;
                    }
                }
                const double elapsed=filter_end-started;
                const size_t current=bot->belief.states.size();
                bool published=false;
                if(early.result){
                    auto legal=actions(bot->belief.states.front());
                    auto move=early.result->first;
                    if(std::none_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(move);}))
                        throw std::logic_error("early result outside current legal set");
                    m=std::move(early.result->second);
                    if(now()<deadline){choice=uci(move);published=true;}
                }else if(!empty && !early.interrupted && now()<deadline){
                    try{
                        auto result=bot->search->solve(bot->belief,bot->history,
                            std::min(1.,std::max(.01,(bank-(now()-started)-.5)/2)),rounds,!rounds,deadline);
                        choice=uci(result.first);m=std::move(result.second);
                    }catch(const Deadline&){bot->reset_search();}
                }
                if(prefix){
                    if(empty || choice=="-")throw std::runtime_error("prefix failed");
                    bot->record_move(parse_move(forced));choice=forced;
                }
                m.flag("earlyAttempt",attempted);m.flag("earlyLaunchFailure",launch_failed);
                m.flag("earlyCovered",early.covered);m.flag("earlyUsed",published);
                m.flag("earlyStale",early.result.has_value()&&!published);
                m.flag("earlyInterrupted",early.interrupted);
                m.set("overlappedSeconds",early.covered?std::max(0.,std::min(filter_end,early.ended)-early.began):0.);
                m.set("measuredSeconds",now()-entered);
                if(audit)m.text("uciReceipt",std::to_string(bot->evaluators.front()->order_receipt));
