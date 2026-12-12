// The square masks hold one bit per complete input board. Replies are emitted in
// the reference traversal order so the below-cap unordered_set has the same order.
struct SliderTile {
    static constexpr size_t width = 64;
    U destinations[64][width]{};

    SliderTile(const State* states, size_t count) {
        U occupied[64]{}, origins[3][64]{}, seen[3]{};
        const U all = count == width ? ~U(0) : (bit(count) - 1);
        const U common = states[0].occupied();
        U squares = common;
        while (squares) occupied[pop(squares)] = all;
        for (size_t i = 0; i < count; ++i) {
            const U lane = bit(i);
            const auto& s = states[i];
            U changed = s.occupied() ^ common;
            while (changed) occupied[pop(changed)] ^= lane;
            for (int kind = 2; kind <= 4; ++kind) {
                U src = s.colors[s.turn] & s.pieces[kind];
                seen[kind-2] |= src;
                while (src) origins[kind-2][pop(src)] |= lane;
            }
        }
        constexpr int directions[8][2] = {{1,0},{-1,0},{0,1},{0,-1},{1,1},{1,-1},{-1,1},{-1,-1}};
        for (int kind = 2; kind <= 4; ++kind) {
            while (seen[kind-2]) {
                const int from = pop(seen[kind-2]);
                for (int dir = kind == 2 ? 4 : 0; dir < (kind == 3 ? 4 : 8); ++dir) {
                    U lanes = origins[kind-2][from], ray = 0;
                    int file = from % 8, rank = from / 8;
                    while (lanes) {
                        file += directions[dir][0];
                        rank += directions[dir][1];
                        if (unsigned(file) >= 8 || unsigned(rank) >= 8) break;
                        const int to = 8 * rank + file;
                        ray |= bit(to);
                        U blocked = lanes & occupied[to];
                        lanes &= ~blocked;
                        while (blocked) destinations[from][pop(blocked)] |= ray;
                    }
                    while (lanes) destinations[from][pop(lanes)] |= ray;
                }
            }
        }
    }
};

// Priority partitions are disjoint. Each sweep keeps a sorted, distinct prefix
// and drops only keys dominated by at least limit different full board states.
struct RankCollector {
    size_t limit, buffered = 0;
    U salt;
    bool bounded = false;
    RankedBoard ceiling{};
    std::array<std::vector<RankedBoard>, 16> bins;

    RankCollector(size_t limit, U salt) : limit(limit), salt(salt) {}

    void compact() {
        size_t remaining = limit;
        for (auto& bin : bins) {
            if (!remaining) { bin.clear(); continue; }
            std::sort(bin.begin(), bin.end());
            bin.erase(std::unique(bin.begin(), bin.end(), [](const RankedBoard& a, const RankedBoard& b) {
                return a.priority == b.priority && a.board == b.board;
            }), bin.end());
            if (bin.size() >= remaining) {
                bin.resize(remaining);
                ceiling = bin.back();
                bounded = true;
            }
            remaining -= bin.size();
        }
        buffered = limit - remaining;
    }

    void offerRanked(const RankedBoard& entry) {
        if (bounded && !(entry < ceiling)) return;
        bins[entry.priority >> 60].push_back(entry);
        if (++buffered >= limit + std::max<size_t>(256, limit/2)) compact();
    }

    void offer(const State& board) {
        U h = U(Hash{}(board)) ^ salt;
        h = (h ^ (h >> 30)) * 0xbf58476d1ce4e5b9ULL;
        h = (h ^ (h >> 27)) * 0x94d049bb133111ebULL;
        offerRanked({h ^ (h >> 31), board});
    }
};

template<bool Batch, bool Collect>
static int engineObserve(void* p, const char* view, double seconds) {
    auto& pool = *static_cast<Pool*>(p);
    try {
        const auto start = Clock::now();
        CompiledView evidence(view, pool.side);
        const bool enemy = pool.started && !pool.pending;
        std::unordered_set<State, Hash> next;
        next.reserve(std::min(pool.capacity, pool.states.size()*2));
        const size_t limit = pool.overflow_sample + pool.spare_limit;
        const U salt = pool.overflow_seed + pool.overflow_updates*0x9e3779b97f4a7c15ULL;
        CompatibleSample reference{limit, salt, {}};
        RankCollector collector(limit, salt);
        bool sampling = false;
        pool.generated = 0;
        auto checkpoint = [&]() {
            if (seconds > 0 && std::chrono::duration<double>(Clock::now()-start).count() > seconds)
                throw std::runtime_error("deadline");
        };
        auto offer = [&](const State& s) {
            if constexpr (Collect) collector.offer(s);
            else reference.offer(s);
        };
        auto add = [&](const State& child, bool check, bool mover) {
            if ((++pool.generated & 4095) == 0) checkpoint();
            if (!evidence.accepts(child, check, mover)) return;
            if (sampling) { offer(child); return; }
            next.insert(child);
            if (next.size() > pool.capacity) {
                if (!pool.overflow_sample) throw std::runtime_error("capacity");
                size_t n = 0;
                for (const auto& state : next) {
                    offer(state);
                    if ((++n & 4095) == 0) checkpoint();
                }
                decltype(next){}.swap(next);
                sampling = true;
            }
        };
        auto generate = [&](const State& s, const SliderTile* tile, size_t index) {
            auto emit = [&](Move m) { add(apply(s,m), true, !pool.side); };
            if constexpr (Batch) {
                if (tile) {
                    tileMoves(s,s.turn,[&](int from) { return tile->destinations[from][index]; },emit);
                    return;
                }
            }
            moves(s,s.turn,emit);
        };
        for (size_t i = 0; i < pool.states.size();) {
            if constexpr (Batch) {
                if (enemy && pool.states.size() - i >= SliderTile::width) {
                    SliderTile tile(pool.states.data()+i, SliderTile::width);
                    for (size_t j = 0; j < SliderTile::width; ++j) generate(pool.states[i+j], &tile, j);
                    i += SliderTile::width;
                    continue;
                }
            }
            const State& s = pool.states[i++];
            if (enemy) generate(s, nullptr, 0);
            else add(s,pool.pending,pool.side);
        }
        std::vector<State> committed, extra;
        if (sampling) {
            committed.reserve(pool.overflow_sample);
            extra.reserve(pool.spare_limit);
            auto keep = [&](const RankedBoard& entry) {
                (committed.size() < pool.overflow_sample ? committed : extra).push_back(entry.board);
            };
            if constexpr (Collect) {
                collector.compact();
                for (const auto& bin : collector.bins) for (const auto& entry : bin) keep(entry);
            } else {
                for (const auto& entry : reference.kept) keep(entry);
            }
        } else {
            if (next.empty()) throw std::runtime_error("empty");
            committed.assign(next.begin(),next.end());
        }
        // No partial products can escape on a real deadline.
        checkpoint();
        if (sampling) {
            if (pool.spare_limit) pool.spare_boards.swap(extra);
            ++pool.overflow_updates;
        }
        pool.states.swap(committed);
        pool.started = true;
        pool.pending = false;
        pool.error.clear();
        return 0;
    } catch(const std::exception& e) {
        pool.error = e.what();
        return -1;
    }
}
