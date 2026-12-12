// Works on one search world. The defender's pre-move view determines which
// attackers it can see. A king can capture a man on its destination.
#pragma once
struct ExitCoverage {
    int plausible = 0;
    int hidden = 0;
};

inline ExitCoverage hidden_exits(const State& s, bool defender) {
    U king = s.colors[defender] & s.pieces[5];
    if (!king) return {};
    int from = __builtin_ctzll(king);
    if (attacked(s, from, !defender)) return {};
    U steps = kings[from] & ~s.colors[defender] & ~(s.pieces[5] & s.colors[!defender]);
    if (!steps) return {};
    U seen = visible(s, defender);
    U occupied = s.occupied() & ~king;
    U known = 0, unknown = 0;
    for (int kind = 0; kind < 6; ++kind) {
        U men = s.pieces[kind] & s.colors[!defender];
        while (men) {
            int src = pop(men);
            U reach = kind == 0 ? pawns[!defender][src] :
                      kind == 1 ? knights[src] :
                      kind == 5 ? kings[src] : slides(src, occupied, kind != 3, kind != 2);
            if (seen & bit(src)) known |= reach;
            else unknown |= reach;
        }
    }
    U plausible = steps & ~known;
    return {__builtin_popcountll(plausible), __builtin_popcountll(plausible & unknown)};
}
