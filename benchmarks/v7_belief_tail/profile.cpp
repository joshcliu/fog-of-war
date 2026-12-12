// Included after the frozen native types and before its observation update.
struct TailProfile {
    bool active = false;
    uint64_t accepted = 0, beforeOverflow = 0, insertsTimed = 0;
    uint64_t afterOverflow = 0, offersTimed = 0;
    double insertSeconds = 0, offerSeconds = 0, transitionSeconds = 0;
    size_t sampledParents = 0, sliders = 0, menus = 0;

    void countMenus(const Pool& pool) {
        std::set<std::tuple<int, int, U>> unique;
        sampledParents = std::min<size_t>(4096, pool.states.size());
        for (size_t i = 0; i < sampledParents; ++i) {
            const auto& s = pool.states[i * pool.states.size() / sampledParents];
            const U own = s.colors[s.turn];
            for (int kind = 2; kind <= 4; ++kind) {
                U origins = own & s.pieces[kind];
                while (origins) {
                    int square = pop(origins);
                    const U destinations = slides(square, s.occupied(), kind != 3, kind != 2) & ~own;
                    unique.emplace(square, kind, destinations);
                    ++sliders;
                }
            }
        }
        menus = unique.size();
    }

    void write() const {
        std::cerr << std::setprecision(15) << accepted << ' ' << beforeOverflow << ' '
                  << insertsTimed << ' ' << insertSeconds << ' ' << afterOverflow << ' '
                  << offersTimed << ' ' << offerSeconds << ' ' << transitionSeconds << ' '
                  << sampledParents << ' ' << sliders << ' ' << menus << '\n';
    }
} profile;

// Deterministic one-in-512 sample with randomized offsets within consecutive groups.
inline bool timeSample(uint64_t n) {
    const uint64_t group = n >> 9;
    const uint64_t mixed = (group ^ (group >> 17)) * 0x9e3779b97f4a7c15ULL;
    return (n & 511) == (mixed >> 55);
}
