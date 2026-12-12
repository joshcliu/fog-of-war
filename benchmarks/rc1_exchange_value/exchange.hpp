// The frozen model estimates how the same material difference changes with remaining force.
#pragma once
#include "exchange_parameters.hpp"
namespace obscuro {
inline double exchange_value(const State& board, double stockfish) {
    if (stockfish == -1. || stockfish == 1.) return stockfish;
    constexpr int price[] = {1, 3, 3, 5, 9};
    int white = 0, black = 0;
    for (int piece = 0; piece < 5; ++piece) {
        white += price[piece] * __builtin_popcountll(board.pieces[piece] & board.colors[1]);
        black += price[piece] * __builtin_popcountll(board.pieces[piece] & board.colors[0]);
    }
    if (white == black) return stockfish;
    // tanh(a+b) lets us add a log-odds residual while preserving the parent's utility scale.
    static const auto corrections = [] {
        std::array<std::array<double,79>,19> table{};
        for (int lead = -9; lead <= 9; ++lead) for (int total = 0; total <= 78; ++total) {
            double phase = 1. - total / 78.;
            table[lead+9][total] = std::tanh(.5 * exchange_beta * (lead/5.) * (phase-exchange_center));
        }
        return table;
    }();
    const double delta = corrections[std::clamp(white-black,-9,9)+9][std::min(78,white+black)];
    return (stockfish + delta) / (1. + stockfish * delta);
}
}
