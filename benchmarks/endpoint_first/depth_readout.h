// Read-only diagnostic bindings shared by old and new inference kernels.
extern "C" size_t ef_current_count(void* p) {
    return static_cast<wb::Belief*>(p)->layers.back().size();
}

extern "C" const char* ef_depths(void* p) {
    auto* b=static_cast<wb::Belief*>(p);
    std::map<size_t,std::pair<size_t,wb::Mass>> levels;
    for(const auto& [depth,id]:b->ready) {
        const auto& n=*b->nodes[id];wb::Mass mass=n.pending;
        if(n.active>0) {
            wb::Mass suffix=0;
            for(size_t j=n.cursor;j<n.probabilities.size();++j)suffix+=n.probabilities[j];
            mass+=n.active*suffix;
        }
        auto& row=levels[depth];++row.first;row.second+=mass;
    }
    std::ostringstream out;out<<std::setprecision(21);
    for(const auto& [depth,row]:levels)out<<depth<<' '<<row.first<<' '<<row.second<<'\n';
    wb::text=out.str();return wb::text.c_str();
}
