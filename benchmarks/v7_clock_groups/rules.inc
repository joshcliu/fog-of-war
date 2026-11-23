int main(){
    initialize();size_t cases=0,spills=0;
    for(const std::string fen:{
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 40",
        "4k3/8/8/3pP3/8/8/4K3/8 w - d6 0 53",
        "4k3/8/8/8/3Pp3/8/4K3/8 b - d3 0 53",
        "4k3/P7/8/8/8/8/4K3/8 w - - 0 70",
        "7k/8/8/3Q~4/8/4K3/1p6/8 b - - 0 62"}){
        State first=from_fen(fen);
        std::set<std::string> sights;
        const bool side=!first.turn;
        moves(first,first.turn,[&](Move m){
            State next=apply(first,m);
            if(survived(next,first.turn))sights.insert(observation(next,side));
        });
        for(const auto& sight:sights) for(size_t cap:{2,10000}){
            Pool p(side,cap);p.overflow_sample=p.spare_limit=1;p.started=true;p.states.clear();
            for(int clock:{0,1,63,64,98,99}){State s=first;s.halfmove=clock;p.states.push_back(s);}
            Pool orig=p;auto rc=oracle_observe(&orig,sight.c_str(),0.);
            auto rc2=fb_observe(&p,sight.c_str(),0.);
            if(rc!=rc2 || orig.error!=p.error || p.generated!=orig.generated)return 2;
            if(!rc){
                if(p.overflow_updates){
                    if(p.states!=orig.states || p.spare_boards!=orig.spare_boards)return 3;
                    ++spills;
                }else{
                    if(orig.overflow_updates){
                        orig=Pool(side,10000);orig.started=true;orig.states.clear();
                        for(int clock:{0,1,63,64,98,99}){State s=first;s.halfmove=clock;orig.states.push_back(s);}
                        if(oracle_observe(&orig,sight.c_str(),0.))return 4;
                    }
                    std::unordered_set<State,Hash> wanted(orig.states.begin(),orig.states.end());
                    if(wanted.size()!=p.states.size())return 5;
                    for(const State& s:p.states)if(!wanted.erase(s))return 6;
                    if(!wanted.empty())return 7;
                }
            }
            ++cases;
        }
    }
    if(!cases||!spills)return 8;
    std::cout<<"{\"comparisons\":"<<cases<<",\"sampledParity\":"<<spills<<"}\n";
}
