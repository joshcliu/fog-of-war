// Adjacent blocks use the serial insertion order. Only the second block buffers
// accepted children; the coordinator alone owns deduplication and sampling.
constexpr size_t tile=2048;
if(enemy && seconds==0. && pool.states.size()>=2*tile){
    struct Block { uint64_t generated=0; std::vector<State> accepted; };
    for(size_t first=0;first<pool.states.size();first+=2*tile){
        const auto mid=std::min(first+tile,pool.states.size());
        const auto end=std::min(mid+tile,pool.states.size());
        auto right=std::async(end>mid?std::launch::async:std::launch::deferred,[&,mid,end]{
            Block block;
            for(size_t i=mid;i<end;++i){
                const auto& s=pool.states[i];
                moves(s,s.turn,[&](Move m){
                    ++block.generated;
                    const auto child=apply(s,m);
                    if(child.halfmove<100 && survived(child,!pool.side) && evidence.matches(child))
                        block.accepted.push_back(child);
                });
            }
            return block;
        });
        for(size_t i=first;i<mid;++i){
            const auto& s=pool.states[i];
            moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});
        }
        auto block=right.get();
        pool.generated+=block.generated;
        for(const auto& child:block.accepted) store(child);
    }
}else{
    for(const auto& s:pool.states) {
        if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});
        else add(s,pool.pending,pool.side);
    }
}
