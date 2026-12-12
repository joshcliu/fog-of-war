// Both fitting and native search call this function on a hypothetical transition.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>

namespace king_horizon {
constexpr size_t width = 21;
using Features = std::array<double, width>;
inline int count(U set) { return __builtin_popcountll(set); }

inline U attackers(const State& s, int sq, bool side) {
    U occupied = s.occupied();
    return s.colors[side] & ((pawns[!side][sq] & s.pieces[0]) |
        (knights[sq] & s.pieces[1]) | (kings[sq] & s.pieces[5]) |
        (slides(sq,occupied,true,false) & (s.pieces[2] | s.pieces[4])) |
        (slides(sq,occupied,false,true) & (s.pieces[3] | s.pieces[4])));
}

struct Position {
    std::array<U,2> sight;
    explicit Position(const State& board): sight{visible(board,false),visible(board,true)} {}
};

inline Features features(const State& parent, const Position& previous, const State& s,
                         const Position& current, bool attacker) {
    bool defender = !attacker;
    U enemyKing = s.colors[defender] & s.pieces[5];
    if (!enemyKing) throw std::runtime_error("Missing king at live frontier");
    int king = __builtin_ctzll(enemyKing);
    U own = s.colors[attacker], defense = s.colors[defender];
    U unseen = ~current.sight[defender];
    U direct = attackers(s,king,attacker);
    U ring = kings[king], vacant = ring & ~defense;
    U checkingSliders = (s.pieces[2] | s.pieces[3] | s.pieces[4]) & own;
    U discovered = 0;
    // Remove only the first occupied squares when testing for a second slider
    // on a ray; restrict the result to formerly screened lines.
    U first = slides(king,s.occupied(),true,true) & s.occupied();
    U behind = s.occupied() & ~first;
    discovered = checkingSliders & ~first & (
        (slides(king,behind,true,false) & (s.pieces[2]|s.pieces[4])) |
        (slides(king,behind,false,true) & (s.pieces[3]|s.pieces[4])));
    int material = 0;
    constexpr int weights[] = {1,3,3,5,9};
    for (int k=0;k<5;++k) material += weights[k]*(count(own&s.pieces[k])-count(defense&s.pieces[k]));
    U oldKing=parent.pieces[5]&parent.colors[defender];
    U oldThreat=oldKing?attackers(parent,__builtin_ctzll(oldKing),attacker):0;
    bool defendingTurn = s.turn == defender;
    return {1., double(defendingTurn), std::clamp(material/18.,-2.,2.),
        count(s.occupied())/32., std::min(s.halfmove,100)/100.,
        double(bool(direct)), double(bool(direct&unseen)), double(bool(direct&~oldThreat)),
        double(bool(direct&unseen&~previous.sight[defender])),
        count(ring&current.sight[attacker])/8., count(vacant)/8.,
        count(vacant&~current.sight[attacker])/8., count(ring&defense&s.pieces[0])/4.,
        double(bool(discovered)), double(bool(discovered&unseen)),
        double(bool(enemyKing&current.sight[attacker])), count(checkingSliders&unseen)/5.,
        double(bool((s.pieces[4]&own)&unseen)), double(bool((s.pieces[4]&own)&current.sight[defender])),
        (std::min(king%8,7-king%8)+std::min(king/8,7-king/8))/6.,
        double(defendingTurn)*count(vacant&current.sight[attacker])/8.};
}
}

