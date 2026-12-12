#include "kernel.cpp"
// Fault injection only; never linked into a playing release.
extern "C" const char* cb_peek(void* p) {
    wb::text=static_cast<carried::Bank*>(p)->publication;return wb::text.c_str();
}
extern "C" int cb_identity_faults(void* p) {
    auto* s=static_cast<carried::Bank*>(p);int caught=0;
    const int m=s->b->model;s->b->model=1-m;
    try{s->advance(.001,1);}catch(const std::exception&){++caught;}s->b->model=m;
    if(!s->b->events.empty()) {
        const auto old=s->b->events[0].own;s->b->events[0].own="invalid";
        try{s->advance(.001,1);}catch(const std::exception&){++caught;}s->b->events[0].own=old;
    }
    return caught;
}
