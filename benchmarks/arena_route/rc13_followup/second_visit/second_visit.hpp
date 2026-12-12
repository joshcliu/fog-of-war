// This history belongs to one hypothetical board inside the player's own search.
inline bool four_ply_return(const std::shared_ptr<const Trail>& current) {
    if (!current || current->depth < 4 || current->position.halfmove < 4) return false;
    auto previous = current;
    for (int i = 0; i < 4; ++i) {
        previous = previous->previous;
        if (!previous) return false;
    }
    const State& a = current->position;
    const State& b = previous->position;
    if (a.pieces != b.pieces || a.colors != b.colors || a.turn != b.turn || a.rights != b.rights)
        return false;
    return repetition_key(a) == repetition_key(b);
}

inline std::atomic<uint64_t> priced_second_visits{0};
inline double second_visit_value(const std::shared_ptr<const Trail>& trail, double value, double draw_share) {
    if (draw_share == 0. || !four_ply_return(trail)) return value;
    priced_second_visits.fetch_add(1, std::memory_order_relaxed);
    return (1. - draw_share) * value;
}
