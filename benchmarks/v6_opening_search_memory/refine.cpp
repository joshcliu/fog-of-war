// The solve receives the two private views before the future transcript queries are read.
#include "belief.cpp"
#include "adaptive.hpp"
#include "lineage_index.hpp"

int main(int argc, char** argv) {
    try {
        require(argc == 8, "packed-image opener own-view reply-view engine seconds seed");
        initialize();
        PrivateReply key{argv[2], argv[3], argv[4]};
        Options options;
        options.engine = argv[5];
        options.seed = std::stoull(argv[7]);
        options.paper_v2 = options.deep_reserve = true;
        options.capacity = 4000000;
        options.overflow_sample = 262144;
        Agent actor(true, options);
        auto observe = [&](const std::string& view) {
            observe_pool(actor.belief, view);
            actor.history = actor.recall.append(actor.history, "o:" + view);
        };
        observe(observation(actor.belief.states.at(0), true));
        actor.record_move(parse_move(key.move));
        observe(key.own_view);
        observe(key.reply_view);
        auto& search = *actor.search;
        Search staging(true, actor.recall, actor.evaluators, actor.rng, options.worlds);
        auto page = packed::load(staging, key, actor.history, argv[1], infinity);
        size_t compatible = 0;
        for (const auto& r : page.roots)
            compatible += r.node->histories[true] == actor.history;
        require(compatible == actor.belief.states.size(), "opening history disagrees with live belief");
        search.opening_harvest.emplace(std::move(page.roots));
        search.generation = 1;
        search.previous_value = page.previous;
        const auto result = search.solve(actor.belief, actor.history, std::stod(argv[6]));
        require(search.fresh_roots == 0, "unexpected reset of private opening support");
        std::cout << "{\"move\":" << quote(uci(result.first)) << ",\"privateBoards\":" << compatible
                  << ",\"work\":" << result.second.json() << "}" << std::endl;
        answer_queries(actor.recall, search.roots);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
