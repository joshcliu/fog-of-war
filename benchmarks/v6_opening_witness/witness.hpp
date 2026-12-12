// Get the unique predecessor in Fog chess for a *hypothetical* ply-one board.
inline std::optional<Move> opening_witness(const State& board) {
    static const auto positions=[] {
        std::unordered_map<State,std::optional<Move>,Hash> table;
        const auto start=Pool(true,1).states.front();
        moves(start,true,[&](Move m){
            auto next=::apply(start,m);
            if(!survived(next,true))return;
            auto item=table.emplace(next,m);
            if(!item.second)item.first->second.reset();
        });
        return table;
    }();
    const auto it=positions.find(board);
    if(it==positions.end())return {};
    return it->second;
}
