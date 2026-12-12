// Compute exactly the same leaf utility as leaf(). The private reply distribution is
// needed only when different replies in its nonzero support have different outcomes.
double leaf(const State& b, bool hero, const double* logits, const double* head) {
    if (can_take_king(b)) return -1.;
    if (b.halfmove >= 100) return 0.;
    const double material = board_value(b, hero);
    const U own = b.colors[b.turn];
    const U own_king = b.pieces[5] & own;
    if (survived(b, b.turn)) {
        // In Fog of War an attacked destination is still a legal king move.
        if (kings[__builtin_ctzll(own_king)] & ~own) return material;
        U own_knights = b.pieces[1] & own;
        while (own_knights) if (knights[pop(own_knights)] & ~own) return material;
        return menu(b).empty() ? 1. : material;
    }
    const auto choices = menu(b);
    if (choices.empty()) return 1.;
    U known = own;
    for (const Move m : choices) {
        known |= bit(m.to);
        if ((b.pieces[0] & bit(m.from)) && m.to == b.ep && !(b.occupied() & bit(m.to)) &&
            m.from % 8 != m.to % 8)
            known |= bit(m.to + (b.turn ? -8 : 8));
    }
    std::vector<unsigned char> flags;
    flags.reserve(choices.size());
    size_t supported = 0, losses = 0, all_losses = 0;
    for (const Move m : choices) {
        const State child = ::apply(b, m);
        const bool loses = can_take_king(child);
        // A visibly provable attack implies an actual attack. A safe move always stays.
        const bool retained = !loses || !known_exposed(child, b.turn, known | bit(m.from) | bit(m.to));
        flags.push_back((retained ? 2 : 0) | (loses ? 1 : 0));
        supported += retained;
        losses += retained && loses;
        all_losses += loses;
    }
    const auto losing_count = supported ? losses : all_losses;
    if (losing_count == 0) return material;
    const auto probs = policy(observation(b, b.turn), b.turn, choices, logits, head);
    double remaining = 0., win = 0.;
    for (size_t i = 0; i < choices.size(); ++i)
        if (flags[i] & 2) remaining += probs[i];
    for (size_t i = 0; i < choices.size(); ++i) {
        if (flags[i] & 1)
            win += remaining > 0. ? ((flags[i] & 2) ? probs[i] / remaining : 0.) : probs[i];
    }
    return win + (1.-win)*material;
}
