double leaf(const State& b, bool hero, const double* logits, const double* head) {
    if (can_take_king(b)) return -1.;
    if (b.halfmove >= 100) return 0.;
    const auto choices = menu(b);
    if (choices.empty()) return 1.;
    double expected = 0.;
    for (const auto& reply : responses(b, choices, logits, head)) {
        if (reply.mass == 0.) continue;
        const State& child = reply.board;
        double value;
        if (can_take_king(child)) value = 1.;
        else if (child.halfmove >= 100) value = 0.;
        else {
            // At least one king step suffices under the Fog of War movement rules.
            const U own = child.colors[child.turn];
            const U king = child.pieces[5] & own;
            const bool king_step = king && (kings[__builtin_ctzll(king)] & ~own);
            value = !king_step && menu(child).empty() ? -1. : board_value(child, hero);
        }
        expected += reply.mass * value;
    }
    return expected;
}
