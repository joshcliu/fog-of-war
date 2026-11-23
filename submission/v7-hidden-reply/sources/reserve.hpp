// The active pool uses the original bottom-k ranks. Only the following ranks
// of the most recent overflow are stored here, at the same observation boundary.
struct ReserveHistory {
    struct Operation { bool move; std::string text; };
    std::deque<Operation> queue;
    size_t commits=0; // Anchor generation consumed by the shared DFS cursor.
    Pool anchor;
    DeepFirst cursor;
    size_t attempts=0, successes=0, last_count=0;
    double last_seconds=0.;

    ReserveHistory(bool side,uint64_t seed):anchor(side,1),cursor(seed){
        anchor.states.clear();
    }
    void snapshot(Pool& live){
        anchor.states.clear();
        anchor.states.swap(live.spare_boards);
        anchor.started=true;anchor.pending=false;
        queue.clear();++commits;
    }
    void record(bool own,const std::string& text){
        if(!anchor.states.empty())queue.push_back({own,text});
    }
    bool restore(Pool& live,double bank){
        ++attempts;
        const double start=now();
        const double deadline=start+std::max(0.,std::min({5.,bank*.10,bank-2.}));
        auto boards=cursor.find(anchor,*this,deadline,1);
        if(!boards.empty()){
            // After the first verified path, widen from other independent
            // parents, retaining time to publish a normal search decision.
            auto extra=cursor.find(anchor,*this,std::min(deadline,now()+.15),255);
            std::unordered_set<State,Hash> seen(boards.begin(),boards.end());
            for(const auto& s:extra)if(seen.insert(s).second)boards.push_back(s);
        }
        last_count=boards.size();last_seconds=now()-start;
        std::cerr<<"v5-deep-reserve boards="<<last_count<<" seconds="<<last_seconds
                 <<" operations="<<queue.size()<<" parents="<<cursor.roots_seen<<std::endl;
        if(boards.empty())return false;
        live.states=std::move(boards);live.started=true;live.pending=false;live.error.clear();
        ++successes;
        return true;
    }
};
