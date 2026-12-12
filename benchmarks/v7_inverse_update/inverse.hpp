// Necessary conditions for a parent board and an ordinary hidden move to
// produce the received observation. The full compiled matcher still runs on
// every surviving child, including visibility, game counters and king safety.
struct InverseObservation : CompiledView {
    using CompiledView::CompiledView;

    U disagreements(const State& parent) const {
        U wrong = (parent.colors[side] ^ ours) |
                  ((parent.colors[!side] & known) ^ colors[!side]);
        for (size_t kind = 0; kind < pieces.size(); ++kind)
            wrong |= (parent.pieces[kind] & known) ^ pieces[kind];
        return wrong;
    }

    bool permits(const State& parent, Move move, U wrong) const {
        const U from = bit(move.from);
        const U to = bit(move.to);
        const bool castle = (parent.pieces[5] & from) && std::abs(move.to - move.from) == 2;
        const bool en_passant = (parent.pieces[0] & from) && move.to == parent.ep &&
                                !(parent.occupied() & to) && move.from % 8 != move.to % 8;
        if (castle || en_passant) return true;
        if ((wrong & ~(from | to)) || (occupied & from)) return false;
        if (!(known & to)) return true;
        if (!(colors[!side] & to)) return false;
        const int arriving = move.promotion >= 0 ? move.promotion : parent.kind(move.from);
        return (pieces[arriving] & to) != 0;
    }
};
