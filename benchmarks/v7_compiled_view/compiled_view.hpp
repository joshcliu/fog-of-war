// Included after the frozen Evidence definition. All inputs are the player's observation.
struct CompiledView : Evidence {
    U fixedVisible;
    U pawnOrigins;
    U pawnAttacks = 0;

    CompiledView(const char* view, bool observer) : Evidence(view, observer),
        fixedVisible(ours), pawnOrigins(pieces[0] & ours) {
        for (int kind = 1; kind <= 5; ++kind) {
            U origins = pieces[kind] & ours;
            while (origins) {
                const int from = pop(origins);
                if (kind == 1) fixedVisible |= knights[from];
                else if (kind == 5) fixedVisible |= kings[from];
                else fixedVisible |= slides(from, occupied, kind != 3, kind != 2);
            }
        }
        // The first unknown square along an unobstructed ray would itself be visible.
        // Thus a matching observation supplies every ray through its first blocker.
        // A castling destination is already on the corner rook's unobstructed ray.
        U origins = pawnOrigins;
        while (origins) pawnAttacks |= pawns[side][pop(origins)];
    }

    U forward(U mask) const { return side ? mask << 8 : mask >> 8; }

    bool matches(const State& state) const {
        if ((state.occupied() & known) != occupied || state.colors[side] != ours ||
            (state.colors[!side] & known) != colors[!side]) return false;
        for (int kind = 0; kind < 6; ++kind) {
            if ((state.pieces[kind] & known) != pieces[kind]) return false;
        }

        const U empty = ~state.occupied();
        const U push = forward(pawnOrigins) & empty;
        const U firstRankAfterPush = U(255) << (side ? 16 : 40);
        U mask = fixedVisible | push | (forward(push & firstRankAfterPush) & empty) |
                 (pawnAttacks & state.colors[!side]);
        if (state.turn == side && state.ep >= 0 && state.ep / 8 == (side ? 5 : 2) &&
            (empty & pawnAttacks & bit(state.ep))) {
            mask |= bit(state.ep) | bit(state.ep + (side ? -8 : 8));
        }
        return mask == known;
    }

    bool accepts(const State& child, bool check, bool mover) const {
        if (child.halfmove >= 100 || !matches(child)) return false;
        if (!check) return true;
        // Any observer piece attacking the opposing king sees that square.
        if (mover != side && !(pieces[5] & colors[mover])) {
            return (child.pieces[5] & child.colors[mover]) &&
                   (child.pieces[5] & child.colors[!mover]);
        }
        return survived(child, mover);
    }
};
