// Diagnostic readout and delayed-arrival injection for the new kernel.
#include "kernel.cpp"

namespace {
struct Shadow {
    bool initialized=false;
    size_t events=0, compactions=0;
    std::map<size_t,wb::Mass> values;
};
thread_local std::map<void*,Shadow> shadows;
}

extern "C" void wb_delta_forget(void* p) {shadows.erase(p);}
extern "C" const char* wb_delta(void* p) {
    try {
        auto* b=static_cast<wb::Belief*>(p);auto& s=shadows[p];
        const bool reset=!s.initialized || s.events!=b->events.size() || s.compactions!=b->compactions;
        if(reset) {s.values.clear();s.events=b->events.size();s.compactions=b->compactions;s.initialized=true;}
        std::ostringstream out;out<<std::setprecision(21)<<reset<<'\n';
        size_t found=0;
        for(const auto& [key,id]:b->layers.back()) {
            const auto& n=*b->nodes[id];auto it=s.values.find(id);
            if(it==s.values.end() || it->second!=n.incoming) {
                out<<wb::canonical(n.board,true)<<'\t'<<n.incoming<<'\t'<<wb::encode(n.reps)<<'\n';
                s.values[id]=n.incoming;
            }
            ++found;
        }
        if(found!=s.values.size())throw std::runtime_error("current endpoint lost a node without an endpoint reset");
        wb::text=out.str();return wb::text.c_str();
    } catch(const std::exception& e) {wb::error=e.what();return nullptr;}
}

// Qualification-only injection, never linked into a playing projection library.
extern "C" int qf_recreate_seed(void* ptr,const char* fen,const char* repetition,double mass) {
    try {
        auto* b=static_cast<wb::Belief*>(ptr);
        if(!b->ready.empty() || !b->quiescent.empty() || !b->layers[0].empty() ||
           b->events.empty() || b->compactions || !b->retired)
            throw std::runtime_error("not a fully propagated retired seed");
        auto s=from_fen(fen);auto reps=wb::decode(repetition);
        if(reps.empty())reps[wb::canonical(s,false)]=1;
        if(!b->add(s,reps,0,mass))throw std::runtime_error("seed capacity exhausted");
        return 0;
    }catch(const std::exception& e){wb::error=e.what();return -1;}
}
extern "C" size_t qf_retired_ahead(void* ptr) {
    return static_cast<wb::Belief*>(ptr)->retired_ahead;
}
