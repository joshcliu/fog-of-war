#include "belief.cpp"
#include "runtime.hpp"
#include "../reply_hazard.hpp"
#include <iostream>

// The parent and child are reconstructed for offline grading only.
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    initialize();
    setenv("FOW_EVAL_COMMAND", "evalmoves", 1);
    obscuro::Evaluator evaluator(argv[1]);
    State board{};
    std::string game, token, white, black;
    bool candidate_white = false;
    int ply = 0;
    std::cout << std::setprecision(15);
    while (std::cin >> token) {
        if (token == "GAME") {
            std::cin >> game >> candidate_white;
            board = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
            ply = 0;
            continue;
        }
        bool has_next;
        std::cin >> white >> black >> has_next;
        if (white != observation(board, true) || black != observation(board, false))
            throw std::runtime_error("private view disagrees: " + game);
        Move played{};
        bool found = false;
        moves(board, board.turn, [&](Move move) {
            if (uci(move) == token) { played = move; found = true; }
        });
        if (!found) throw std::runtime_error("illegal recorded action: " + game);
        State next = ::apply(board, played);
        ++ply;
        if (next.turn == candidate_white && has_next) {
            if (obscuro::terminal(next)) throw std::runtime_error("terminal game continued: " + game);
            int king = __builtin_ctzll(next.pieces[5] & next.colors[next.turn]);
            if (attacked(next, king, !next.turn)) {
                bool seen = known_attack(next, king, !next.turn, visible(next, next.turn));
                double white_value = evaluator.children(board, {played}, {next}).at(0);
                double score = candidate_white ? white_value : -white_value;
                std::cout << game << ' ' << ply << ' ' << seen << ' ' << score << '\n';
            }
        }
        board = next;
    }
}
