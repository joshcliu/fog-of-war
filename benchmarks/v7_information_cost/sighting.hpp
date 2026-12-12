// Inputs are the responding player's consecutive observations and current legal moves.
inline std::vector<size_t> sighting_captures(const std::string& before, const std::string& after,
                                            const std::vector<Move>& legal, bool white) {
    const std::string enemy = white ? "pnbrqk" : "PNBRQK";
    const std::string own = white ? "PNBRQK" : "pnbrqk";
    constexpr int price[] = {1,3,3,5,9,100};
    int best = 2;
    std::vector<size_t> selected;
    for (size_t i=0; i<legal.size(); ++i) {
        const Move move = legal[i];
        const auto victim = enemy.find(after[move.to]);
        if (victim == 5) return {};  // Preserve the native immediate king capture.
        const auto attacker = own.find(after[move.from]);
        if (victim == std::string::npos || attacker == std::string::npos ||
            before[move.to] == after[move.to] || move.promotion >= 0) continue;
        const int spread = price[victim] - price[attacker];
        if (spread < 3 || spread < best) continue;
        if (spread > best) {best = spread; selected.clear();}
        selected.push_back(i);
    }
    return selected;
}
