// Union of all destinations visible under the Fog of War move rules.
inline U bulk_visible(const State& state, bool white) {
    constexpr U file_a = 0x0101010101010101ULL;
    constexpr U file_h = file_a << 7;
    const U own = state.colors[white], enemy = state.colors[!white];
    const U occupied = own | enemy;
    const U pawns_here = own & state.pieces[0];
    const U single = (white ? pawns_here << 8 : pawns_here >> 8) & ~occupied;
    const U twice = white ? (single & (U(255) << 16)) << 8
                          : (single & (U(255) << 40)) >> 8;
    const U diagonal = white
        ? ((pawns_here & ~file_a) << 7) | ((pawns_here & ~file_h) << 9)
        : ((pawns_here & ~file_h) >> 7) | ((pawns_here & ~file_a) >> 9);
    U seen = own | single | (twice & ~occupied) | (diagonal & enemy);
    if (white == state.turn && state.ep >= 0 && state.ep / 8 == (white ? 5 : 2)) {
        const U target = bit(state.ep);
        if ((diagonal & target) && !(occupied & target))
            seen |= target | (white ? target >> 8 : target << 8);
    }
    for (U pieces = own & state.pieces[1]; pieces;) seen |= knights[pop(pieces)];
    for (U pieces = own & state.pieces[5]; pieces;) seen |= kings[pop(pieces)];
    for (U pieces = own & (state.pieces[2] | state.pieces[3] | state.pieces[4]); pieces;) {
        const int square = pop(pieces);
        const U source = bit(square);
        seen |= slides(square, occupied, !(state.pieces[3] & source), !(state.pieces[2] & source));
    }
    // A castle requires a clear line from the rook to the king. The rook
    // therefore already sees the king's destination on either wing.
    return seen;
}
