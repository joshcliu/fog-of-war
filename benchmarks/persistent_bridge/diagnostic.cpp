// Fault-injection exports exist only in the qualification build.
#include "kernel.cpp"
extern "C" int ps_model_mutation(void* p) {
    auto* s=static_cast<persistent_bridge::Sampler*>(p);const int old=s->b->model;
    s->b->model=old^1;bool refused=false;
    try{s->identity();}catch(const std::exception&){refused=true;}
    s->b->model=old;return refused;
}
extern "C" int ps_history_mutation(void* p) {
    auto* s=static_cast<persistent_bridge::Sampler*>(p);if(s->b->events.empty())return -1;
    const auto old=s->b->events[0].own;s->b->events[0].own+="x";bool refused=false;
    try{s->identity();}catch(const std::exception&){refused=true;}
    s->b->events[0].own=old;return refused;
}
