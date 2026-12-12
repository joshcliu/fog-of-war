static void engineContract() {
    initialize();
    const std::array<std::string,8> fens = {{
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
        "4k3/8/8/2PpP3/8/8/8/4K3 w - d6 0 4", "4k3/8/8/8/2pPp3/8/8/4K3 b - d3 0 4",
        "4k3/2P4p/7N/8/7r/8/1p6/4K3 w - - 0 4", "4k3/8/8/8/3q~4/8/R7/4K3 w - - 99 8",
        "8/8/8/3P4/8/8/8/3K4 w - - 0 7", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"}};
    std::vector<State> worlds;
    for (const auto& fen : fens) {
        const State s = from_fen(fen);
        worlds.push_back(s);
        moves(s,s.turn,[&](Move m){worlds.push_back(apply(s,m));});
    }
    for (size_t off=0; off<worlds.size(); off+=64) {
        const size_t n=std::min<size_t>(64,worlds.size()-off);
        SliderTile tile(worlds.data()+off,n);
        for(size_t i=0;i<n;++i) {
            const auto& s=worlds[off+i];
            std::vector<std::string> a,b;
            moves(s,s.turn,[&](Move m){a.push_back(uci(m));});
            tileMoves(s,s.turn,[&](int from){return tile.destinations[from][i];},[&](Move m){b.push_back(uci(m));});
            if(a!=b) throw std::runtime_error("ordered moves disagree");
        }
    }
    for(bool ties:{true,false}) {
        std::set<RankedBoard> expected;
        RankCollector collector(17,0);
        for(int pass=0;pass<12;++pass) for(size_t i=0;i<worlds.size();++i) {
            RankedBoard entry{ties?U(42):U(Hash{}(worlds[i])),worlds[i]};
            collector.offerRanked(entry);
            expected.insert(entry);
            if(expected.size()>17)expected.erase(std::prev(expected.end()));
        }
        collector.compact();
        auto it=expected.begin();
        for(const auto& bin:collector.bins) for(const auto& entry:bin) {
            if(it==expected.end()||entry<*it||*it<entry)throw std::runtime_error("ranked tie or duplicate failure");
            ++it;
        }
        if(it!=expected.end())throw std::runtime_error("missing retained board");
    }
    Pool pool(false,10);
    pool.overflow_sample=3;pool.spare_limit=2;pool.started=true;
    pool.states.assign(256,worlds[0]);pool.spare_boards={worlds[1]};
    auto before=pool.states, reserve=pool.spare_boards;
    const auto view=observation(apply(worlds[0],parse_move("a1a2")),false);
    if(!engineObserve<true,true>(&pool,view.c_str(),1e-12)||pool.error!="deadline"||
        pool.states!=before||pool.spare_boards!=reserve||pool.overflow_updates||!pool.started||pool.pending)
        throw std::runtime_error("deadline published partial state");
}
