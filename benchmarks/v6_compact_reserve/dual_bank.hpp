// One private observation boundary per bank. Replacing a bank frees its old allocation.
struct CompactAnchor {
    std::optional<PrivateAnchorLayout> layout;
    std::vector<PrivateAnchorEntry> entries;

    void reset(const State& first, bool side, size_t n) {
        layout.emplace(first,side);
        entries.clear();
        entries.reserve(n);
    }
    void add(const State& board) { entries.push_back(layout->pack(board)); }
    size_t bytes() const { return sizeof(*this) + entries.capacity()*sizeof(PrivateAnchorEntry); }
};

void save_parent_sample(CompactAnchor& saved, const std::vector<State>& states,
                        bool side, size_t limit, U seed) {
    size_t needed=std::min(limit,states.size());
    saved.reset(states.at(0),side,needed);
    std::mt19937_64 gen(seed);
    for (size_t i=0; i<states.size() && needed; ++i) {
        size_t left=states.size()-i;
        if (needed == left || std::uniform_int_distribution<size_t>(0,left-1)(gen)<needed) {
            saved.add(states[i]);
            --needed;
        }
    }
}
