// Private shadow of the last completed belief. The caller owns the exact pool.
#pragma once
#include "belief.cpp"
#include "adaptive.hpp"

namespace preview {
using namespace obscuro;

constexpr size_t parent_count = 1024;
constexpr size_t search_roots = 32;

struct Packet {
    size_t turn;
    std::string previous;
    double bank;
    std::vector<std::string> views;
};

struct Answer {
    Metrics metrics;
    std::string move;
    std::vector<State> roots;
};

class Shadow {
    bool side;
    Pool pool;
    RNG sample_rng, search_rng;
    Recall recall;
    Hist history;
    bool exhausted = false;
    std::vector<std::unique_ptr<Evaluator>> evaluators;
public:
    Shadow(bool side, uint64_t seed, const std::string& engine):
        side(side), pool(side,262144), sample_rng(seed ^ 0x4bb1e407ecfb4a25ULL),
        search_rng(seed ^ 0x851a9a2dc9e6714bULL), history(0) {
        evaluators.push_back(std::make_unique<Evaluator>(engine));
    }

    void remember(const std::string& event) {
        history = recall.append(history,event);
    }

    void anchor(const Pool& source) {
        auto indices = sample_indices(source.states.size(),parent_count,sample_rng);
        pool.states.clear();
        for (auto i : indices) pool.states.push_back(source.states.at(i));
        pool.pending = source.pending;
        pool.started = source.started;
        exhausted = pool.states.empty();
    }

    Answer play(const Packet& packet, double started) {
        Answer out;
        out.metrics.set("turn",packet.turn);
        out.metrics.set("parents",pool.states.size());
        // Leave time for the persisted result to reach the wrapper.
        double deadline = started + packet.bank - std::min(2.,packet.bank*.25) - .05;
        if (packet.previous != "-") {
            if (!exhausted && fb_move(&pool,packet.previous.c_str())) throw std::runtime_error(pool.error);
            remember("a:"+packet.previous);
        }
        for (const auto& view : packet.views) {
            if (!exhausted && fb_observe(&pool,view.c_str(),0.)) {
                if (pool.error != "empty") throw std::runtime_error(pool.error);
                exhausted = true;
                pool.states.clear();
            }
            remember("o:"+view);
        }
        out.metrics.set("survivors",pool.states.size());
        if (pool.states.size()>parent_count) {
            auto indices = sample_indices(pool.states.size(),parent_count,sample_rng);
            if (fb_retain(&pool,indices.data(),indices.size())) throw std::runtime_error(pool.error);
        }
        out.metrics.set("retained",pool.states.size());
        out.metrics.set("sampleSeconds",now()-started);
        if (!exhausted && now()<deadline) {
            Search search(side,recall,evaluators,search_rng,search_roots);
            search.paper_v2 = true;
            try {
                auto result = search.solve(pool,history,.35,0,false,deadline);
                out.move = uci(result.first);
                out.metrics.set("iterations",search.iterations);
                for (const auto& root : search.roots) out.roots.push_back(root.node->board);
            } catch (const Deadline&) {}
        }
        out.metrics.set("readySeconds",now()-started);
        out.metrics.text("move",out.move);
        return out;
    }
};
}

