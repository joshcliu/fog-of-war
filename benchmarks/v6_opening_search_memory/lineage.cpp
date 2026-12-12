// Offline only. Query the original prepared nodes by White's private transcript.
#include "belief.cpp"
#include "adaptive.hpp"
#include "lineage_index.hpp"

int main(int argc, char** argv) {
    try {
        require(argc == 5, "packed-file own-move after-own-view reply-view");
        initialize();
        PrivateReply key{argv[2], argv[3], argv[4]};
        Recall recall;
        std::vector<std::unique_ptr<Evaluator>> evaluators;
        RNG rng(1);
        Search search(true, recall, evaluators, rng, 256);
        const auto initial = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        auto history = packed::private_history(recall, key, initial);
        const auto page = packed::load(search, key, history, argv[1], infinity);
        answer_queries(recall, page.roots);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
