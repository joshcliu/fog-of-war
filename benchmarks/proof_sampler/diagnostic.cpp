#include "kernel.cpp"
extern "C" int xp_identity_faults(void* p) {
    auto* s=static_cast<proof_sampler::Sampler*>(p);int rejected=0;
    const int original=s->b->model;s->b->model=1-original;
    try{s->identity();}catch(const std::runtime_error&){++rejected;}
    s->b->model=original;
    if(!s->b->events.empty()) {
        const auto own=s->b->events[0].own;s->b->events[0].own="invalid";
        try{s->identity();}catch(const std::runtime_error&){++rejected;}
        s->b->events[0].own=own;
    }
    return rejected;
}
