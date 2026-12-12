// On first overflow the enumerator transfers both its exact set and input cursor.
// lagging full beliefs never enter search; witnesses follow every intervening
// observation and actual own move under the frozen rules.
Move clock_reference(double bank){
    const double start=now();
    bool already=bool(clock_tracker);
    for(const auto& view:observations){
        if(clock_tracker)clock_tracker->append(false,view);
        else {
            try{observe_pool(belief,view);}
            catch(const std::runtime_error& e){
                if(!clock_tracker||std::string(e.what())!="Native belief: clock handoff")throw;
            }
        }
        history=recall.append(history,"o:"+view);
        if(!clock_tracker)peak=std::max(peak,belief.states.size());
    }
    observations.clear();
    if(!clock_tracker){
        double elapsed=now()-start;
        double left=restored_bank>=0?restored_bank-(now()-clock_branch_started):bank-elapsed;
        restored_bank=-1.;
        auto [move,m]=search->solve(belief,history,std::min(options.seconds,std::max(.01,(left-.5)/2)),options.rounds,options.parallel);
        last_metrics=std::move(m);last_metrics.set("beliefSeconds",elapsed);add_metrics();return move;
    }
    // The historical fork harness restores the exact bank at the handoff.
    // Normal play measures prefix work against the same real turn clock.
    double ref=now(),remaining=bank-(ref-start);
    if(!already&&restored_bank>=0){remaining=restored_bank-(ref-clock_branch_started);restored_bank=-1.;}
    double allow=std::clamp(1.2+remaining/40.,0.,5.);
    allow=std::min(allow,std::max(0.,remaining-2.0));
    clock_tracker->advance(belief,ref+allow,clock_test_steps);
    bool pending=!clock_tracker->queue.empty();
    Pool& current=pending?clock_tracker->witnesses:belief;
    double belief_elapsed=now()-ref, left=remaining-belief_elapsed;
    Move move;
    bool ready=pending?clock_tracker->witness_current():!current.states.empty();
    if(ready){
        auto result=search->solve(current,history,std::min(options.seconds,std::max(.01,(left-.5)/2)),options.rounds,options.parallel);
        move=result.first;last_metrics=std::move(result.second);
    }else{
        move=fallback.choose();last_metrics=Metrics{};last_metrics.set("positions",0);
    }
    last_metrics.text("clockPolicy",!pending?"full":ready?"witnesses":"privateFallback");
    last_metrics.set("clockQueue",clock_tracker->queue.size());last_metrics.set("clockCommits",clock_tracker->commits);
    last_metrics.set("clockResumes",clock_tracker->resumes);last_metrics.set("clockPauses",clock_tracker->pauses);
    last_metrics.set("clockWork",clock_tracker->work);last_metrics.set("clockAllowance",allow);
    last_metrics.set("clockBank",remaining);last_metrics.set("beliefSeconds",ref-start+belief_elapsed);
    last_metrics.set("clockSliceSeconds",belief_elapsed);add_metrics();return move;
}
