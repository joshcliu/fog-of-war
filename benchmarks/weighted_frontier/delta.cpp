// Diagnostic readout only. The frozen frontier kernel is included unchanged.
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
