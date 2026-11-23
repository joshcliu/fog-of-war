// Reuse a legal and observation-compatible move list only inside this one update.
struct ReplyMask {
    size_t representative=0, remaining=0, generated=0;
    std::vector<Move> moves;
    bool ready=false;
};
struct SameGeometryHash {
    const std::vector<State>* rows;
    size_t operator()(size_t id)const{
        State s=(*rows)[id];s.halfmove=0;return Hash{}(s);
    }
};
struct SameGeometry {
    const std::vector<State>* rows;
    bool operator()(size_t i,size_t j)const{
        const State& a=(*rows)[i];const State& b=(*rows)[j];
        return a.pieces==b.pieces && a.colors==b.colors && a.promoted==b.promoted && a.rights==b.rights &&
               a.ep==b.ep && a.turn==b.turn && a.fullmove==b.fullmove;
    }
};
template<class Commit> void replay_compatible_moves(Pool& pool,const Evidence& ev,Commit commit){
    const auto& states=pool.states;
    std::unordered_map<size_t,ReplyMask,SameGeometryHash,SameGeometry> masks(0,SameGeometryHash{&states},SameGeometry{&states});
    masks.reserve(states.size());
    for(size_t i=0;i<states.size();++i)++masks[i].remaining;
    for(size_t i=0;i<states.size();++i){
        const State& s=states[i];
        auto entry=masks.find(i);
        auto& mask=entry->second;
        if(mask.ready){
            pool.generated+=mask.generated;
            for(Move m:mask.moves){
                State child=apply(s,m);
                if(child.halfmove<100)commit(child);
            }
        }else{
            const bool cache=mask.remaining>1;
            moves(s,s.turn,[&](Move m){
                ++pool.generated;++mask.generated;
                State child=apply(s,m);
                if(!survived(child,s.turn) || !ev.matches(child))return;
                if(cache)mask.moves.push_back(m);
                if(child.halfmove<100)commit(child);
            });
            mask.ready=cache;
        }
        if(!--mask.remaining)masks.erase(entry);
    }
}
