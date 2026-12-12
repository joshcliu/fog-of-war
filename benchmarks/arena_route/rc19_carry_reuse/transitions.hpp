// Included after Node and Root inside obscuro. Buffers belong to one Search.
struct CarryTransitions {
    static constexpr size_t max_parents = 256, max_edges = 8192;
    using EventHashes = std::array<uint64_t,3>;
    struct Edge { Move move; State child; EventHashes events; };
    struct Span { size_t first, count; };
    struct Generation {
        std::vector<Edge> edges;
        std::unordered_map<State,Span,Hash> parents;
        void clear() { parents.clear(); edges.clear(); }
    };
    bool enabled=false;
    int root_ply=-1;
    Generation old, current;
    std::unordered_set<State,Hash> donor;
    std::unordered_map<const Node*,Span> authorized;
    size_t eligible=0,stored=0,overflow=0,hits=0,reused_edges=0;

    void rotate(int ply_now) {
        if(!enabled)return;
        std::swap(old,current);
        current.clear();
        donor.clear();
        authorized.clear();
        root_ply=ply_now;
        eligible=stored=overflow=hits=reused_edges=0;
    }
    // Caller holds the existing publication lock. Keep only geometry two plies ahead.
    void remember(const State& parent, const std::vector<Move>& list,
                  const std::vector<State>& children,
                  const std::vector<std::array<std::string,3>>& events) {
        if(!enabled || ply(parent)!=root_ply+2 || list.empty() || current.parents.count(parent))return;
        ++eligible;
        if(current.parents.size()>=max_parents || list.size()>max_edges-current.edges.size()){
            ++overflow;return;
        }
        if(list.size()!=children.size() || list.size()!=events.size())throw std::logic_error("incomplete transition");
        if(current.edges.capacity()<max_edges)current.edges.reserve(max_edges);
        const Span span{current.edges.size(),list.size()};
        for(size_t i=0;i<list.size();++i){
            EventHashes keys{};
            for(size_t k=0;k<3;++k)keys[k]=Recall::digest(events[i][k]);
            current.edges.push_back({list[i],children[i],keys});
        }
        current.parents.emplace(parent,span);
        ++stored;
    }
    template<class Selected>
    void before_cap(const std::vector<Root>& candidates,Hist actual,bool me,const Selected& selected){
        if(!enabled)return;
        for(const auto& r:candidates)
            if(r.node->histories[me]==actual && !r.node->children.empty() &&
               selected.count(r.node->board) && old.parents.count(r.node->board))
                donor.insert(r.node->board);
    }
    // Called exclusively from the existing weighted, unrepresented-root insertion.
    void authorize(const NodePtr& new_root) {
        if(!enabled || !donor.count(new_root->board))return;
        authorized.emplace(new_root.get(),old.parents.at(new_root->board));
    }
    // Read concurrently while building roots. The old buffer is immutable until all workers join.
    const Span* get(const Node* n) const {
        if(!enabled)return nullptr;
        auto it=authorized.find(n);
        return it==authorized.end()?nullptr:&it->second;
    }
    void finish_roots(){
        if(enabled){authorized.clear();donor.clear();old.clear();}
    }
};
