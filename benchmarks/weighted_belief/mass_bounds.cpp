// Unqualified diagnostic extension: no playing-bot activation.
// Includes the unchanged, qualified probability kernel and projected readout.
#include "projection.cpp"

extern "C" const char* wb_mass_bounds(void* p) {
    auto* b=static_cast<wb::Belief*>(p);
    wb::Mass unresolved=0;
    for(const auto& n:b->nodes) {
        if(n.depth==b->events.size())continue; // already a current endpoint
        unresolved+=n.pending;
        if(n.active>0) {
            // active is the whole frozen increment; only its unvisited action
            // suffix remains unresolved. Counting active in full would count
            // contributions already present in descendant nodes twice.
            wb::Mass suffix=0;
            for(size_t j=n.cursor;j<n.probabilities.size();++j)suffix+=n.probabilities[j];
            unresolved+=n.active*suffix;
        }
    }
    const wb::Mass current=b->total(),upper=current+unresolved;
    std::ostringstream out;out<<std::setprecision(21)
        <<current<<' '<<unresolved<<' '<<upper<<' '
        <<(upper>0?unresolved/upper:-1); // -1: no posterior, not zero error
    wb::text=out.str();return wb::text.c_str();
}
