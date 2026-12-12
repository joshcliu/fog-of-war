// Private to the read-only tree worker until joined. Only complete rows enter the map.
struct ChildGeometry {
    Move move;
    State child;
    std::array<std::array<char,64>,2> views;
};
struct GeometryRow { const ChildGeometry* moves; size_t count; };

struct TurnGeometry {
    static constexpr size_t capacity=16u*1024u*1024u;
    std::unique_ptr<std::byte[]> storage{new std::byte[capacity]};
    std::pmr::monotonic_buffer_resource arena{storage.get(),capacity,std::pmr::null_memory_resource()};
    std::pmr::unordered_map<State,GeometryRow,Hash> rows{&arena};
    size_t hits=0, children_used=0;
    uint64_t generation;
    Hist history;
    int ply;
    bool capped=false;
    double began=now(), ended=began;

    TurnGeometry(uint64_t gen,Hist h,int target):generation(gen),history(h),ply(target){}
    const GeometryRow* lookup(const State& b) const {
        auto it=rows.find(b);return it==rows.end()?nullptr:&it->second;
    }
};
