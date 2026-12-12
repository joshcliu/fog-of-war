// The fixed native heuristic, evaluated on an explicit private legal-action set.
// A visible-only board cannot regenerate its visibility mask: a hidden piece
// directly in front of a pawn blocks its push without becoming visible itself.
#include "../../native/belief.cpp"
#include "../../native/knowledge.hpp"

int main() {
    initialize(); std::cout << std::setprecision(17);
    std::string line;
    try {
        while (std::getline(std::cin, line)) {
            if (line.empty()) continue;
            auto a = line.find('\t'), b = line.find('\t', a + 1);
            if (a == std::string::npos || b == std::string::npos)
                throw std::runtime_error("Expected FEN, private observation and legal actions");
            State board = from_fen(line.substr(0, a));
            std::string view = line.substr(a + 1, b - a - 1);
            Evidence exact(view, board.turn);
            if (board.pieces != exact.pieces || board.colors != exact.colors)
                throw std::runtime_error("FEN contains different or hidden pieces");
            // visible_policy internally reconstructs visibility, but uses only
            // the resulting pieces. Require those pieces to remain identical.
            Evidence recomputed(observation(board, board.turn), board.turn);
            if (recomputed.pieces != exact.pieces || recomputed.colors != exact.colors)
                throw std::runtime_error("Native visible scorer changed known pieces");
            std::vector<Move> expected;
            for (auto m : obscuro::actions(board)) {
                if (view[m.to] == '?') continue;
                // Own nonknight movement paths and castling corridors must be
                // observed, including b-file on queenside castling.
                int kind = board.kind(m.from); bool allowed = true;
                if (kind != 1) {
                    int df = m.to % 8 - m.from % 8, dr = m.to / 8 - m.from / 8;
                    int steps = std::max(std::abs(df), std::abs(dr));
                    int step = (df > 0 ? 1 : df < 0 ? -1 : 0) + 8 * (dr > 0 ? 1 : dr < 0 ? -1 : 0);
                    for (int i = 1; i < steps; ++i) allowed &= view[m.from + i * step] != '?';
                }
                if (kind == 5 && std::abs(m.to - m.from) == 2) {
                    int rank = board.turn ? 0 : 7;
                    for (int file = m.to > m.from ? 5 : 1; file <= (m.to > m.from ? 6 : 3); ++file)
                        allowed &= view[rank * 8 + file] == '-';
                }
                if (allowed) expected.push_back(m);
            }
            std::vector<Move> list; std::istringstream input(line.substr(b + 1)); std::string token;
            while (input >> token) list.push_back(parse_move(token));
            if (list.empty() || list.size() != expected.size())
                throw std::runtime_error("Private action count mismatch");
            for (size_t i = 0; i < list.size(); ++i)
                if (uci(list[i]) != uci(expected[i])) throw std::runtime_error("Private legal actions differ");
            auto scores = obscuro::visible_policy(board, list);
            auto probabilities = obscuro::opponent_policy(board, list);
            std::cout << "{\"observation\":" << obscuro::quote(view) << ",\"moves\":[";
            for (size_t i = 0; i < list.size(); ++i) {
                if (i) std::cout << ',';
                std::cout << "{\"uci\":" << obscuro::quote(uci(list[i])) << ",\"score\":" << scores[i]
                          << ",\"probability\":" << probabilities[i] << '}';
            }
            std::cout << "]}" << std::endl;
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n'; return 1;
    }
}
