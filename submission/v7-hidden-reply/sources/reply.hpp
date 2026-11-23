// Post-move boards come from v7's private root sample. Only the reply model
// sees a simulated opponent view. The exact board is used to referee its moves.
namespace hidden_reply {
inline U attackers(const State& board, int square, bool side) {
    U pieces = (pawns[!side][square] & board.pieces[0])
             | (knights[square] & board.pieces[1]) | (kings[square] & board.pieces[5])
             | (slides(square, board.occupied(), true, false) & (board.pieces[2] | board.pieces[4]))
             | (slides(square, board.occupied(), false, true) & (board.pieces[3] | board.pieces[4]));
    return pieces & board.colors[side];
}
struct Opportunity {
    double mass = 0.;
    unsigned hidden = 0, safe = 0, legal = 0;
    std::string likeliest;
};
inline Opportunity assess(const State& board) {
    Opportunity result;
    const bool defender = board.turn;
    if (!survived(board, !defender) || board.halfmove >= 100) return result;
    const auto menu = actions(board);
    result.legal = menu.size();
    if (menu.size() < 2) return result;
    const U observed = visible(board, defender);
    std::vector<size_t> losing;
    for (size_t i = 0; i < menu.size(); ++i) {
        const State after = ::apply(board, menu[i]);
        const U king = after.colors[defender] & after.pieces[5];
        if (!king) continue;
        const U sources = attackers(after, __builtin_ctzll(king), !defender);
        if (!sources) ++result.safe;
        else if (!(sources & observed)) losing.push_back(i);
    }
    result.hidden = losing.size();
    if (losing.empty() || !result.safe) return result;
    const Vec predicted = private_reply::policy(observation(board, defender), defender, menu,
                                  private_reply::reply_logits, private_reply::reply_context);
    size_t lead = losing.front();
    for (size_t i : losing) {
        result.mass += predicted[i];
        if (predicted[i] > predicted[lead]) lead = i;
    }
    result.likeliest = uci(menu[lead]);
    return result;
}
}
