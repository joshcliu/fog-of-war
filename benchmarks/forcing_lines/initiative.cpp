// Search from the attacker's present turn, where all its own pieces are visible.
#include "search.cpp"

extern "C" int initiative_plans(const char* const* fens,int n,const char* view,const char* reference,
                                char* moves_out,int* stats) {
    try {
        initialize();
        Witnesses f;
        int live=0;
        for (int i=0;i<n;++i) {
            const State b=from_fen(fens[i]);
            if (observation(b,b.turn)!=view || !legal(b,parse_move(reference))) return -1;
            if (ending(b,b.turn)) continue;
            ++live;
            discover(b,b.turn,f);
        }
        Witnesses constrained;
        for (const auto& [s,count]:f.first_only)
            if (s==reference) constrained.first_only[s]=count;
        for (const auto& [s,count]:f.two)
            if (s.first==reference) constrained.two[s]=count;
        auto [top,wins]=best(f);
        auto [native,native_wins]=best(constrained);
        std::strcpy(moves_out,top.first.c_str());
        std::strcpy(moves_out+6,top.second.c_str());
        std::strcpy(moves_out+12,native.first.c_str());
        std::strcpy(moves_out+18,native.second.c_str());
        stats[0]=live;stats[1]=wins;stats[2]=native_wins;
        return 1;
    } catch(const std::exception&) {return -1;}
}

extern "C" int initiative_evaluate(const char* const* fens,int n,const char* view,
                                   const char* first,const char* second,int* stats) {
    try {
        initialize();
        Assessment assess;
        int exposure=0,live=0;
        const auto m=parse_move(first);
        for(int i=0;i<n;++i) {
            const State b=from_fen(fens[i]);
            if (observation(b,b.turn)!=view || !legal(b,m)) return -1;
            if (ending(b,b.turn)) continue;
            ++live;
            const auto post=::apply(b,m);
            exposure+=!survived(post,b.turn);
            assess.add(b,b.turn,{first,second});
        }
        stats[0]=live;stats[1]=assess.oracle;stats[2]=exposure;
        return assess.oracle+exposure<=live ? 1 : -2;
    } catch(const std::exception&) {return -1;}
}
