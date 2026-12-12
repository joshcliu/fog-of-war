// Laboratory fork at the actual reserve call. Both copies have identical clocks,
 // active and saved boards, parent cursor, random state, and private transcript.
#define main previous_probe_main
#include "cold_contract.cpp"
#undef main

int main(int argc, char** argv) {
    try {
        if (argc != 5) throw std::runtime_error("side seed bank first-mode required");
        initialize();
        const bool side = std::string(argv[1]) == "white";
        const auto seed = std::stoull(argv[2]);
        const double bank = std::stod(argv[3]);
        const bool first_mode = std::string(argv[4]) == "siblings";
        Probe base(side, seed, 4000000, 262144, 491520, true);
        double turn_start = now();
        for (std::string line; std::getline(std::cin, line);) {
            if (line == "begin") { turn_start = now(); continue; }
            if (line == "turn") {
                if (base.empty) throw std::runtime_error("earlier exhaustion");
                ++base.turns;
                continue;
            }
            if (line != "last") { base.op(line); continue; }
            if (!base.empty || !base.reserve.anchor.root_count())
                throw std::runtime_error("missing original recovery trigger");
            const double available = std::max(0., bank - std::min(2., bank * .25) - (now() - turn_start));
            const double allowance = std::max(0., std::min({5., available * .1, available - 2.}));
            for (bool mode : {first_mode, !first_mode}) {
                Probe branch = base;
                branch.reserve.sibling_mode = mode;
                bool ok = branch.reserve.restore(branch.pool, available);
                const auto& r = branch.reserve;
                std::cout << "{\"mode\":\"" << (mode ? "siblings" : "ordinary")
                          << "\",\"ownTurn\":" << base.turns + 1 << ",\"seconds\":" << number(r.last_seconds)
                          << ",\"allowed\":" << number(allowance) << ",\"siblingSeconds\":" << number(r.sibling_seconds)
                          << ",\"siblings\":" << r.sibling_count << ",\"visitedParents\":" << r.cursor.roots_seen
                          << ",\"fens\":[";
                if (ok) for (size_t i = 0; i < branch.pool.states.size(); ++i) {
                    if (i) std::cout << ',';
                    std::cout << '"' << to_fen(branch.pool.states[i]) << '"';
                }
                std::cout << "]}" << std::endl;
            }
            return 0;
        }
        throw std::runtime_error("incomplete private stream");
    } catch (const std::exception& err) { std::cerr << err.what() << std::endl; return 1; }
}
