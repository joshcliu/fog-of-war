// Exact port of the frozen Python static-exchange recurrence, diagnostic only.
// Pins and promotion choices are deliberately treated as in that recurrence.
#include <array>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>

namespace {
using Board = std::array<int, 64>;
using Clock = std::chrono::steady_clock;
constexpr int VALUE[] = {0, 100, 320, 330, 500, 900, 20000};
struct Expired {};

bool attacks(const Board& b, int from, int to) {
    const int p = b[from], role = std::abs(p);
    const int dx = to % 8 - from % 8, dy = to / 8 - from / 8;
    if (!p || from == to) return false;
    if (role == 1) return std::abs(dx) == 1 && dy == (p > 0 ? 1 : -1);
    if (role == 2) return std::abs(dx) * std::abs(dy) == 2;
    if (role == 6) return std::max(std::abs(dx), std::abs(dy)) == 1;
    const bool diagonal = std::abs(dx) == std::abs(dy);
    const bool straight = dx == 0 || dy == 0;
    if (!((role == 3 && diagonal) || (role == 4 && straight)
          || (role == 5 && (diagonal || straight)))) return false;
    const int sx = (dx > 0) - (dx < 0), sy = (dy > 0) - (dy < 0);
    for (int x = from % 8 + sx, y = from / 8 + sy;
         x != to % 8 || y != to / 8; x += sx, y += sy) {
        if (b[y * 8 + x]) return false;
    }
    return true;
}

int see(const Board& b, int to, bool white, Clock::time_point end) {
    if (Clock::now() >= end) throw Expired{};
    if (!b[to]) return 0;
    int best = -1, cost = 20001;
    // Python SquareSet iterates a1..h8; equal-value ties use the first square.
    for (int from = 0; from < 64; ++from) {
        if (!b[from] || (b[from] > 0) != white || !attacks(b, from, to)) continue;
        const int v = VALUE[std::abs(b[from])];
        if (v < cost) { best = from; cost = v; }
    }
    if (best == -1) return 0;
    Board next = b;
    next[to] = b[best]; next[best] = 0;
    return std::max(0, VALUE[std::abs(b[to])] - see(next, to, !white, end));
}
}

// bb: white occupancy, black occupancy, pawns, knights, bishops, rooks, queens,
// kings. No FEN serialization, board mutation or access to hidden referee data.
extern "C" int fow_max_material_gain(const uint64_t* bb, int white_turn,
    int my_white, double min_cp, double seconds) noexcept {
    if (!bb || (white_turn != 0 && white_turn != 1) || (my_white != 0 && my_white != 1)
        || !std::isfinite(min_cp) || min_cp < 0 || min_cp > 20000
        || !std::isfinite(seconds) || seconds < 0 || seconds > .05) return -1;
    if (seconds == 0) return -2;
    if (bb[0] & bb[1]) return -1;
    uint64_t pieces = 0;
    for (int i = 2; i < 8; ++i) {
        if (pieces & bb[i]) return -1;
        pieces |= bb[i];
    }
    if (pieces != (bb[0] | bb[1])) return -1;
    Board b{};
    for (int sq = 0; sq < 64; ++sq) {
        const uint64_t bit = uint64_t{1} << sq;
        for (int role = 1; role <= 6; ++role) {
            if (bb[role + 1] & bit) b[sq] = (bb[0] & bit) ? role : -role;
        }
    }
    const auto end = Clock::now() + std::chrono::duration_cast<Clock::duration>(
        std::chrono::duration<double>(seconds));
    // Pseudo-legal captures cannot target a same-color piece.
    if (white_turn == my_white) return 0;
    try {
        int best = 0;
        for (int target = 0; target < 64; ++target) {
            if (Clock::now() >= end) throw Expired{};
            if (!b[target] || (b[target] > 0) != bool(my_white)
                || std::abs(b[target]) == 6 || VALUE[std::abs(b[target])] < min_cp) continue;
            best = std::max(best, see(b, target, bool(white_turn), end));
        }
        if (Clock::now() >= end) throw Expired{};
        return best;
    } catch (const Expired&) { return -2; }
      catch (...) { return -3; }
}
