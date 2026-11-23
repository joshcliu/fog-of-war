#pragma once

namespace reply_exchange {
constexpr int worth[6]={1,3,3,5,9,0};
int gain(const State& board, Move move) {
    const int victim=board.kind(move.to);
    const bool ep=board.kind(move.from)==0 && move.from%8!=move.to%8 && victim<0;
    return (victim<0?0:worth[victim])+ep+(move.promotion<0?0:worth[move.promotion]-1);
}
int exchange(const State& board, int target, int remaining) {
    if(remaining<=0 || terminal(board))return 0;
    int best=0;
    for(auto m:actions(board)) {
        if(target>=0 && m.to!=target)continue;
        const bool en_passant=board.kind(m.from)==0 && m.from%8!=m.to%8 && board.kind(m.to)<0;
        if(board.kind(m.to)<0 && !en_passant)continue;
        const int price=gain(board,m);
        if(price<=best)continue;
        const State after=::apply(board,m);
        if(!survived(after,board.turn))continue;
        best=std::max(best,price-exchange(after,m.to,remaining-1));
    }
    return best;
}

int offered_material(const State& board, Move action, const State& next) {
    if (terminal(next)) return 0;
    return std::max(0, exchange(next, -1, 3) - gain(board, action));
}
}  // namespace reply_exchange
