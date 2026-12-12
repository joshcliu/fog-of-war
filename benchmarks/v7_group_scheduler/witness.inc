// Only the diagnostic reads the real position, after all three selections are sealed.
using Witness=std::tuple<int,int,int,int>;
using WitnessSet=std::set<Witness>;
static WitnessSet replies(const State& board,bool us){
    WitnessSet result;
    moves(board,us,[&](Move own){
        auto after=apply(board,own);
        U king=after.pieces[5]&after.colors[us],otherKing=after.pieces[5]&after.colors[!us];
        if(!king||!otherKing)return;
        int royal=__builtin_ctzll(king);
        if(!attacked(after,royal,!us))return;
        moves(after,!us,[&](Move capture){
            if(capture.to==royal)result.emplace(own.from,own.to,own.promotion,capture.from);
        });
    });
    return result;
}
