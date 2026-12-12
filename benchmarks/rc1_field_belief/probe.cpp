// Compile this instrument with the belief.cpp from the submitted archive.
#include "belief.cpp"
#include <iomanip>
#include <iostream>

int main(int argc, char** argv) {
    try {
        if (argc != 3) return 2;
        initialize();
        const bool side = std::string(argv[1]) == "white";
        Pool pool(side, 4000000);
        pool.overflow_sample = 262144;
        pool.overflow_seed = std::stoull(argv[2]);
        size_t turn = 0;
        bool empty = false;
        std::string line;
        auto started = Clock::now();
        while (std::getline(std::cin, line) && line != "seal") {
            if (line.size() == 64) {
                if (!empty && fb_observe(&pool, line.c_str(), 0.)) {
                    if (pool.error != "empty") throw std::runtime_error(pool.error);
                    empty = true;
                    pool.states.clear(); // failed update leaves the old position in the Pool
                }
            } else if (line.rfind("move ", 0) == 0) {
                if (!empty && fb_move(&pool, line.substr(5).c_str()))
                    throw std::runtime_error(pool.error);
                started = Clock::now();
            } else if (line.rfind("turn ", 0) == 0) {
                ++turn;
                double elapsed = std::chrono::duration<double>(Clock::now()-started).count();
                std::cout << "turn " << turn << ' ' << pool.states.size() << ' '
                          << pool.overflow_updates << ' ' << elapsed << '\n';
                const auto mode = line.substr(5);
                if (empty || mode == "-") continue;
                std::vector<Move> choices;
                moves(pool.states.front(), side, [&](Move move) {
                    if (mode == "all" || uci(move) == mode) choices.push_back(move);
                });
                if (choices.empty()) throw std::runtime_error("recorded move unavailable");
                for (const auto move : choices) {
                    size_t exposed = 0, threat = 0, safe_threat = 0;
                    for (const auto& state : pool.states) {
                        const State after = ::apply(state, move);
                        const U king = after.pieces[5] & after.colors[side];
                        const U enemy = after.pieces[5] & after.colors[!side];
                        if (!king || !enemy) throw std::runtime_error("king absent before live decision");
                        bool loses = attacked(after, __builtin_ctzll(king), !side);
                        bool presses = attacked(after, __builtin_ctzll(enemy), side);
                        exposed += loses; threat += presses; safe_threat += !loses && presses;
                    }
                    std::cout << "action " << turn << ' ' << uci(move) << ' ' << exposed
                              << ' ' << threat << ' ' << safe_threat << '\n';
                }
            } else throw std::runtime_error("unknown private input");
        }
        if (line != "seal") throw std::runtime_error("missing private report boundary");
        std::cout << "SEALED" << std::endl;
        // The launcher supplies the FEN only after persisting the full private report.
        if (!std::getline(std::cin,line)) throw std::runtime_error("missing grading position");
        const State truth = from_fen(line);
        const auto found = std::count(pool.states.begin(),pool.states.end(),truth);
        if (found > 1) throw std::runtime_error("duplicate belief board");
        std::cout << "membership " << found << std::endl;
    } catch (const std::exception& error) {std::cerr << error.what() << std::endl; return 1;}
}
