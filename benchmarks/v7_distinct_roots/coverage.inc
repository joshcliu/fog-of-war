    // Diagnostics apply only to the six qualification prefixes. The playing
    // version needs only the already-built set of distinct carried boards.
    struct FloorCoverage {
        U kings = 0;
        std::set<std::string> unsafe;

        void observe(const State& s, bool me) {
            kings |= s.colors[!me] & s.pieces[5];
            moves(s, me, [&](Move m) {
                const State child = ::apply(s, m);
                if ((child.colors[!me] & child.pieces[5]) && !survived(child, me))
                    unsafe.insert(uci(m));
            });
        }

        void log(Metrics& metrics, const std::string& prefix) const {
            std::ostringstream squares, actions;
            for (int square=0; square<64; ++square)
                if ((kings >> square) & 1) squares << square << ' ';
            for (const auto& move : unsafe) actions << move << ' ';
            metrics.text(prefix + "Kings", squares.str());
            metrics.text(prefix + "Threats", actions.str());
        }
    };
    bool distinct_floor = false, report_floor = false, inspected_floor = false;
    size_t carried_paths = 0, carried_states = 0, old_request = 0, new_request = 0;
    FloorCoverage carried_cover, fresh_cover;
