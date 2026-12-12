// Both views belong to the same observer and are separated by exactly one enemy move.
struct ViewDelta {
    enum Verdict { inspect, reject, sameView };
    U sameKnown = 0, changedKnown = 0, dependencies = 0;
    bool unchanged = false;

    ViewDelta(const std::string& previous, const char* current, bool side) {
        const Evidence old(previous, side);
        dependencies = old.known;
        unchanged = previous == current;
        for (int square = 0; square < 64; ++square) {
            if (previous[square] == '?' || current[square] == '?') continue;
            if (previous[square] == current[square]) sameKnown |= bit(square);
            else changedKnown |= bit(square);
        }
        // Empty diagonal captures and blocked pushes may be invisible now, but a
        // change of occupancy there could change the observer's pawn visibility.
        U pawnsLeft = old.ours & old.pieces[0];
        while (pawnsLeft) {
            int from = pop(pawnsLeft), step = side ? 8 : -8;
            dependencies |= pawns[side][from];
            if (from + step >= 0 && from + step < 64) dependencies |= bit(from + step);
            if (from / 8 == (side ? 1 : 6)) dependencies |= bit(from + 2 * step);
        }
    }

    Verdict classify(const State& board, Move move) const {
        const U from = bit(move.from), touched = from | bit(move.to);
        if (move.promotion >= 0 ||
            ((board.pieces[5] & from) && std::abs(move.from - move.to) == 2) ||
            ((board.pieces[0] & from) && (move.to == board.ep || std::abs(move.from - move.to) == 16)))
            return inspect;
        if ((touched & sameKnown) || (changedKnown & ~touched)) return reject;
        if (touched & dependencies) return inspect;
        return unchanged ? sameView : reject;
    }
};
