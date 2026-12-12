// Independent oracle: play each king move, then enumerate every legal capture.
#include "belief.cpp"
#include "hidden_exits.hpp"
#include <random>
#include <stdexcept>
int main() {
    initialize();
    size_t checked = 0, positive = 0;
    std::mt19937 rng(179);
    for (int game = 0; game < 160; ++game) {
        State s = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        for (int ply = 0; ply < 140; ++ply) {
            bool side = s.turn;
            U king = s.colors[side] & s.pieces[5];
            if (!king || !(s.colors[!side] & s.pieces[5])) break;
            int square = __builtin_ctzll(king);
            U seen = visible(s,side);
            ExitCoverage expected = {}, got = hidden_exits(s, side);
            std::vector<Move> actions;
            moves(s,side,[&](Move move) {
                actions.push_back(move);
                if (move.from != square || !(kings[square]&bit(move.to)) ||
                    (s.pieces[5]&bit(move.to)) || attacked(s,square,!side)) return;
                State after = ::apply(s, move);
                bool known = false, unknown = false;
                moves(after, !side, [&](Move reply) {
                    if (reply.to != move.to) return;
                    if (seen & bit(reply.from)) known = true;
                    else unknown = true;
                });
                if (!known) { ++expected.plausible; expected.hidden += unknown; }
            });
            if (got.plausible != expected.plausible || got.hidden != expected.hidden)
                throw std::runtime_error(to_fen(s));
            ++checked;
            positive += got.hidden > 0;
            if (actions.empty()) break;
            s = ::apply(s,actions[rng()%actions.size()]);
        }
    }
    if (checked < 5000 || positive < 100) throw std::runtime_error("insufficient oracle coverage");
    printf("{\"positions\":%zu,\"positive\":%zu}\n",checked,positive);
}
