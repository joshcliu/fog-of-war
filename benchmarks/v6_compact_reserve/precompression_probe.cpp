// Compare two frozen anchors after following the same private move transcript.
#define main prior_diagnostic_entry
#include "cold_contract.cpp"
#undef main

int main(int argc, char** argv) {
    try {
        if (argc != 5) throw std::runtime_error("side, seed, allowance and arm order required");
        initialize();
        const bool side = std::string(argv[1]) == "white";
        const U seed = std::stoull(argv[2]);
        const double allowance = std::stod(argv[3]);
        if (allowance <= 0. || allowance > 5.) throw std::runtime_error("bad allowance");
        Probe live(side, seed, 4000000, 262144, 491520, true);
        ReserveHistory earlier(side, seed);
        size_t previous_size = 0;
        size_t generations = 0;
        double packing_seconds = 0.;
        for (std::string line; std::getline(std::cin, line);) {
            if (line == "begin") continue;
            if (line == "turn") {
                if (live.empty) throw std::runtime_error("empty before recorded origin");
                ++live.turns;
                continue;
            }
            if (line == "last") {
                if (!live.empty || !generations) throw std::runtime_error("missing recorded trigger");
                const bool parents_first = std::string(argv[4]) == "parents";
                for (bool parents : {parents_first, !parents_first}) {
                    auto& reserve = parents ? earlier : live.reserve;
                    reserve.sibling_mode = true;
                    Pool answer(side, 4000000);
                    answer.packed_updates = true;
                    const bool ok = reserve.restore(answer, allowance * 10.);
                    std::cout << "{\"mode\":\"" << (parents ? "parents" : "children")
                              << "\",\"ownTurn\":" << live.turns + 1 << ",\"operations\":" << reserve.queue.size()
                              << ",\"generations\":" << generations << ",\"beforeSize\":" << previous_size
                              << ",\"anchor\":" << reserve.anchor.root_count() << ",\"payloadBytes\":"
                              << reserve.anchor.cold.capacity() * sizeof(PackedBoard)
                              << ",\"allPackingSeconds\":" << number(packing_seconds)
                              << ",\"rootsVisited\":" << reserve.cursor.roots_seen
                              << ",\"seconds\":" << number(reserve.last_seconds) << ",\"fens\":[";
                    if (ok) for (size_t i = 0; i < answer.states.size(); ++i) {
                        if (i) std::cout << ',';
                        std::cout << '"' << to_fen(answer.states[i]) << '"';
                    }
                    std::cout << "]}" << std::endl;
                }
                return 0;
            }
            const bool action = line.rfind("move ", 0) == 0;
            const bool started = live.pool.started, pending = live.pool.pending;
            const size_t n = live.pool.states.size();
            if (live.op(line)) {
                if (action || lab_parents.empty()) throw std::runtime_error("invalid parent snapshot");
                previous_size = n;
                ++generations;
                packing_seconds += lab_packing_seconds;
                earlier.anchor.cold.swap(lab_parents);
                earlier.anchor.cold_anchor = true;
                earlier.anchor.started = started;
                earlier.anchor.pending = pending;
                earlier.queue.clear();
                ++earlier.commits;
            }
            earlier.record(action, action ? line.substr(5) : line);
        }
        throw std::runtime_error("unfinished private wire");
    } catch (const std::exception& err) {
        std::cerr << err.what() << std::endl;
        return 1;
    }
}
