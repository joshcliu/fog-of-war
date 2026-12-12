// With no verified board for this decision, devote at most the first second
// of the existing breadth slice to reaching the latest private observation.
size_t deep_found=0;
bool deep_attempt=options.deep_first && !clock_tracker->queue.empty() &&
                  !clock_tracker->witness_current() && remaining>=10.;
double deep_elapsed=0.;
if(deep_attempt){
    if(!deep_cursor)deep_cursor=std::make_unique<DeepFirst>(belief.overflow_seed);
    auto recovered=deep_cursor->find(belief,*clock_tracker,ref+std::min(1.,allow*.5),
                                     std::min(size_t(32),clock_tracker->width));
    deep_found=recovered.size();
    if(deep_found){
        auto& w=clock_tracker->witnesses;
        w.states=std::move(recovered);w.started=true;w.pending=false;
        clock_tracker->witness_at=clock_tracker->commits+clock_tracker->queue.size();
    }
    deep_elapsed=now()-ref;
}
