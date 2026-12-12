// Current side faces an attack. Test every fog-legal reply including castling.
inline bool forced_king_loss(const State& s) {
    const U king=s.pieces[5]&s.colors[s.turn];
    if(!king || !(s.pieces[5]&s.colors[!s.turn]) || !attacked(s,__builtin_ctzll(king),!s.turn))return false;
    bool any=false,escape=false;
    moves(s,s.turn,[&](Move reply){
        any=true;
        if(escape)return;
        auto next=::apply(s,reply);
        escape=!(next.pieces[5]&next.colors[!s.turn]) || survived(next,s.turn);
    });
    return any && !escape;
}

inline bool winning_threat(const State& s,Move reply) {
    auto after=::apply(s,reply);
    return survived(after,s.turn) && after.halfmove<100 && forced_king_loss(after);
}

inline bool has_winning_threat(const State& s) {
    bool found=false;
    moves(s,s.turn,[&](Move reply){if(!found)found=winning_threat(s,reply);});
    return found;
}
