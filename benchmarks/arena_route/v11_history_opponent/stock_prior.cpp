// Build against the native directory of the immutable submitted v11 package.
#include "belief.cpp"
#include "runtime.hpp"
#include <iomanip>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    try {
        initialize();
        const std::string root(argv[1]);
        policy::Table table;
        policy::Book book;
        if (!table.load(root + "/model/policy.bin") || !book.load(root + "/model/book.bin"))
            throw std::runtime_error("Missing frozen policy files");
        obscuro::Evaluator evaluator(root + "/bin/stockfish14");
        std::string game;
        while (std::getline(std::cin, game)) {
            State state = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
            std::istringstream input(game);
            std::string text;
            int previous = -1;
            while (input >> text) {
                const bool extract = text.at(0) == '*';
                if (extract) text.erase(0, 1);
                const Move played = parse_move(text);
                if (extract) {
                    std::vector<Move> legal;
                    moves(state, state.turn, [&](Move action){ legal.push_back(action); });
                    if (legal.empty() || legal.size() > 256) throw std::runtime_error("Invalid action count");
                    const State actual = ::apply(state, played);
                    const auto next = observation(actual, !state.turn);
                    std::vector<State> boards;
                    for (const auto& action : legal) boards.push_back(::apply(state, action));
                    std::vector<double> values;
                    const U king = state.pieces[5] & state.colors[!state.turn];
                    int engine = 0;
                    if (legal.size() >= 2 && king && !attacked(state, __builtin_ctzll(king), state.turn)) {
                        try {
                            values = evaluator.children(state, legal, boards, obscuro::now() + .25);
                            for (double& value : values) value = float(value * (state.turn ? 1. : -1.));
                            engine = 1;
                        } catch (const std::exception&) {
                            // Exactly the table-only fallback used by the frozen refinement worker.
                            values.clear();
                            engine = -1;
                            evaluator.restart();
                        }
                    }
                    policy::Context ctx(state, previous);
                    const float best = values.empty() ? 0.f : float(*std::max_element(values.begin(), values.end()));
                    std::vector<float> prior;
                    for (size_t i = 0; i < legal.size(); ++i) {
                        int slots[policy::SLOTS];
                        policy::features(state, ctx, legal[i], slots);
                        float logit = table.score(slots);
                        if (!values.empty()) {
                            const float v = float(values[i]);
                            logit += 2.816f*v - 7.948f*std::min(best-v,.3f)
                                + .032f*(v>=best-1e-6f) + .358f*(v>=best-.03f);
                        }
                        prior.push_back(logit);
                    }
                    const float top = *std::max_element(prior.begin(), prior.end());
                    float total = 0.f;
                    for (auto& value : prior) { value = std::exp(value-top); total += value; }
                    for (auto& value : prior) value /= total;
                    if (const auto* entry = book.find(state))
                        book.blend(*entry, legal.data(), int(legal.size()), prior.data());
                    bool found = false;
                    std::cout << observation(state,state.turn) << ' ' << next << ' ' << engine;
                    for (size_t i = 0; i < legal.size(); ++i) {
                        const auto m = uci(legal[i]);
                        found |= m == text;
                        std::cout << ' ' << m << ':' << std::setprecision(9) << prior[i]
                                  << ':' << int(boards[i].halfmove < 100 && survived(boards[i],state.turn) &&
                                                observation(boards[i],!state.turn) == next);
                    }
                    if (!found) throw std::runtime_error("Recorded move missing from frozen legal list: "+text);
                    std::cout << '\n';
                }
                state = ::apply(state,played);
                previous = played.to;
            }
            std::cout << "END" << std::endl;
        }
    } catch (const std::exception& e) {
        std::cerr << e.what() << std::endl;
        return 1;
    }
}
