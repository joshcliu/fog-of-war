// A deferred board is one legal hidden move from an immutable materialized parent.
// The known reply, when present, is the same for every reference in that stage.
struct ChildRef {
    uint32_t parent;
    uint8_t from, to;
    int8_t promotion;
    Move move() const { return {from, to, promotion}; }
};
struct Entry {
    size_t hash;
    ChildRef ref;
};
struct EntryHash {
    size_t operator()(const Entry& e) const { return e.hash; }
};
struct Children {
    const std::vector<State>& parents;
    std::vector<ChildRef> ordered;
    std::optional<Move> own;

    State board(ChildRef ref) const {
        State hidden = ::apply(parents[ref.parent], ref.move());
        return own ? ::apply(hidden, *own) : hidden;
    }
    size_t size() const { return ordered.size(); }
    State operator[](size_t i) const { return board(ordered[i]); }
    State at(size_t i) const { return board(ordered.at(i)); }
};
struct EntryEqual {
    const Children* children;
    bool operator()(const Entry& a, const Entry& b) const {
        return a.hash == b.hash && children->board(a.ref) == children->board(b.ref);
    }
};
class OrderedRefs {
    Children& children;
    std::unordered_set<Entry, EntryHash, EntryEqual> unique;
public:
    OrderedRefs(Children& dest, size_t reserve)
        : children(dest), unique(0, EntryHash{}, EntryEqual{&dest}) { unique.reserve(reserve); }
    size_t add(const State& child, ChildRef ref) {
        unique.insert({Hash{}(child), ref});
        return unique.size();
    }
    void commit() {
        if (unique.empty()) throw std::runtime_error("empty lazy set");
        children.ordered.reserve(unique.size());
        for (const auto& entry : unique) children.ordered.push_back(entry.ref);
    }
};

// This diagnostic admits exact, below-cap windows only. The caller owns the
// original pool throughout so an ineligible turn can always use the eager updater.
static bool deferHidden(const Pool& pool, const std::string& previous,
                        const std::string& view, Children& hidden) {
    if (previous != view || pool.overflow_updates || !pool.started || pool.pending) return false;
    CompiledView evidence(view.c_str(), pool.side);
    OrderedRefs refs(hidden, std::min(pool.capacity, pool.states.size()*2));
    bool over = false;
    for (size_t i=0; i<pool.states.size();) {
        const size_t left = pool.states.size()-i;
        std::optional<SliderTile> tile;
        if (left >= SliderTile::width) tile.emplace(pool.states.data()+i, SliderTile::width);
        size_t n = tile ? SliderTile::width : left;
        for (size_t j=0; j<n && !over; ++j) {
            const State& parent = pool.states[i+j];
            auto emit = [&](Move move) {
                if (over) return;
                State board = ::apply(parent, move);
                if (evidence.accepts(board,true,!pool.side))
                    over = refs.add(board, {uint32_t(i+j), uint8_t(move.from), uint8_t(move.to),
                                             int8_t(move.promotion)}) > pool.capacity;
            };
            if (tile) tileMoves(parent,parent.turn,[&](int f){return tile->destinations[f][j];},emit);
            else moves(parent,parent.turn,emit);
        }
        if (over) return false;
        i += n;
    }
    refs.commit();
    return true;
}
static void recordKnown(const Children& hidden, Move move, Children& after) {
    after.own = move;
    OrderedRefs refs(after, hidden.size());
    for (ChildRef ref : hidden.ordered) {
        State board=hidden.board(ref);
        bool legal=false;
        moves(board,board.turn,[&](Move m){legal |= m.from==move.from && m.to==move.to && m.promotion==move.promotion;});
        if (!legal) throw std::runtime_error("inconsistent own move in lazy set");
        refs.add(::apply(board,move), ref);
    }
    refs.commit();
}
static void resolveOwnView(const Children& after, const std::string& view, Pool& pool) {
    CompiledView evidence(view.c_str(),pool.side);
    std::unordered_set<State, Hash> kept;
    kept.reserve(std::min(pool.capacity,after.size()*2));
    for (ChildRef ref : after.ordered) {
        State board=after.board(ref);
        if (evidence.accepts(board,true,pool.side)) kept.insert(board);
    }
    if (kept.empty()) throw std::runtime_error("empty after own observation");
    pool.states.assign(kept.begin(),kept.end());
    pool.started=true;
    pool.pending=false;
}
