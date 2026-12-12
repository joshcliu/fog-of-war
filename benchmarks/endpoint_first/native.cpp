// Read-only telemetry around the separately qualified quiescent kernel.
#include "projection.cpp"
extern "C" const char* ef_counters(void* p) {
    auto* b=static_cast<wb::Belief*>(p);std::ostringstream out;
    out<<b->live_nodes<<' '<<b->capacity<<' '<<b->transitions<<' '<<b->ready.size();
    wb::text=out.str();return wb::text.c_str();
}
extern "C" const char* ef_storage(void* p) {
    // Structural estimate, not malloc accounting or a safety limit. Process
    // RSS and virtual bytes drive admission; this scan is post-service telemetry.
    auto* b=static_cast<wb::Belief*>(p);size_t nodes=0,reps=0,menus=0,indices=0;
    for(const auto& n:b->nodes)if(n) {
        nodes+=sizeof(wb::Node);
        menus+=n->menu.capacity()*sizeof(Move)+n->probabilities.capacity()*sizeof(double);
        for(const auto& [key,value]:n->reps)
            reps+=sizeof(std::pair<const std::string,int>)+3*sizeof(void*)+key.capacity()+1;
    }
    for(const auto& layer:b->layers) {
        indices+=layer.bucket_count()*sizeof(void*);
        for(const auto& [key,id]:layer)
            indices+=sizeof(std::pair<const std::string,size_t>)+2*sizeof(void*)+key.capacity()+1;
    }
    indices+=b->nodes.capacity()*sizeof(std::unique_ptr<wb::Node>)+b->free_ids.capacity()*sizeof(size_t);
    indices+=b->ready.size()*(sizeof(std::pair<size_t,size_t>)+3*sizeof(void*));
    indices+=b->quiescent.size()*(sizeof(std::pair<size_t,size_t>)+3*sizeof(void*));
    indices+=b->deepest.size()*(sizeof(wb::Belief::DepthPriority)+3*sizeof(void*));
    indices+=b->ranked.size()*(sizeof(wb::Belief::Priority)+3*sizeof(void*));
    std::ostringstream out;out<<nodes<<' '<<reps<<' '<<menus<<' '<<indices;
    wb::text=out.str();return wb::text.c_str();
}

extern "C" const char* qf_retirement(void* p) {
    auto* b=static_cast<wb::Belief*>(p);std::ostringstream out;
    out<<b->retired_ahead<<' '<<b->quiescent.size();
    wb::text=out.str();return wb::text.c_str();
}

#include "depth_readout.h"
