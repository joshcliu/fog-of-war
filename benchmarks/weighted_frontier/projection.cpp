// Aggregate only current endpoint mass; inference implementation is unchanged.
#include "kernel.cpp"
extern "C" const char* wb_projection(void* p) {
    auto* b=static_cast<wb::Belief*>(p);std::map<std::string,wb::Mass> positions;
    for(const auto& [key,id]:b->layers.back()) {
        const auto& n=*b->nodes[id];positions[wb::canonical(n.board,true)]+=n.incoming;
    }
    std::ostringstream out;out<<std::setprecision(21);
    for(const auto& [fen,mass]:positions)out<<fen<<'\t'<<mass<<'\n';
    wb::text=out.str();return wb::text.c_str();
}
