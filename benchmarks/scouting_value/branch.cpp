// One private opponent policy and a short tactical value for each possible follow-up.
#include "../../native/belief.cpp"

namespace {
constexpr int finished = 32;
constexpr int active = 99;
constexpr int pieces[] = {1, 3, 3, 5, 9};

int terminal(const State& s, bool actor) {
    U king = s.colors[!s.turn] & s.pieces[5];
    if (!king || attacked(s, __builtin_ctzll(king), s.turn))
        return s.turn == actor ? finished : -finished;
    if (s.halfmove >= 100) return 0;
    bool available = false;
    moves(s, s.turn, [&](Move) { available = true; });
    return available ? active : (s.turn == actor ? -finished : finished);
}

int leaf(const State& s, bool actor) {
    int score = terminal(s, actor);
    if (score != active) return score;
    int material = 0;
    for (int p = 0; p < 5; ++p)
        material += pieces[p] * (__builtin_popcountll(s.pieces[p] & s.colors[actor]) -
                                 __builtin_popcountll(s.pieces[p] & s.colors[!actor]));
    return std::clamp(material, -16, 16);
}

U priority(U seed, Move m) {
    U x = seed ^ U((m.from * 64 + m.to) * 8 + m.promotion + 1);
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

int capture_value(const State& s, Move m) {
    int p = s.kind(m.to);
    if (p >= 0 && p < 5) return pieces[p];
    return s.kind(m.from) == 0 && m.to == s.ep && m.from % 8 != m.to % 8 ? 1 : 0;
}

std::string simulate(const State& root, const std::string& action, U seed, bool favors_capture) {
    bool actor = root.turn;
    Move selected{};
    bool found = false;
    moves(root, actor, [&](Move m) {
        if (uci(m) == action) { found = true; selected = m; }
    });
    if (!found || terminal(root, actor) != active) throw std::runtime_error("Invalid live root/move");
    auto s = apply(root, selected);
    std::ostringstream output;
    output << observation(s, actor) << '\n';
    int score = terminal(s, actor);
    if (score != active) { output << "- " << score; return output.str(); }
    Move reply{};
    int best_capture = -1;
    U best_order = 0;
    moves(s, s.turn, [&](Move m) {
        int capture = favors_capture ? capture_value(s, m) : 0;
        U order = priority(seed, m);
        if (capture > best_capture || (capture == best_capture && order > best_order)) {
            reply = m; best_capture = capture; best_order = order;
        }
    });
    auto next = apply(s, reply);
    score = terminal(next, actor);
    output << uci(reply) << ' ' << score << '\n';
    if (score != active) return output.str();
    moves(next, actor, [&](Move follow) {
        const State after = apply(next, follow);
        int v = terminal(after, actor);
        if (v == active) {
            v = finished;
            moves(after, after.turn, [&](Move answer) {
                if (v > -finished) v = std::min(v, leaf(apply(after, answer), actor));
            });
        }
        output << uci(follow) << ' ' << v << '\n';
    });
    return output.str();
}
}

extern "C" int scout_branch(const char* fen, const char* move, U seed, int capture,
                            char* out, size_t capacity) {
    try {
        initialize();
        const auto table = simulate(from_fen(fen), move, seed, capture);
        if (table.size() >= capacity) return -2;
        std::memcpy(out, table.c_str(), table.size()+1);
        return 0;
    } catch (const std::exception&) { return -1; }
}
