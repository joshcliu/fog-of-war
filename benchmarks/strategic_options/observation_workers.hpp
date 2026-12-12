// Each information set has its own optimization. Preserve enumeration order
// inside it so that a different CPU schedule cannot change a tie or its mass.
#include <atomic>
#include <future>

namespace options {
struct PendingObservation : Group {
    struct Transition {
        State board;
        double weight;
        std::vector<Move> moves;
    };
    std::vector<Transition> transitions;
};

using Observations = std::map<std::pair<std::string,std::string>, PendingObservation>;

void solve_observations(Observations& groups, const double* logits, const double* head, const Budget& budget) {
    std::vector<PendingObservation*> order;
    order.reserve(groups.size());
    for (auto& item : groups) order.push_back(&item.second);
    // Start the largest groups first. Reordering groups is safe because
    // the final reduction still visits them in the original map order.
    std::stable_sort(order.begin(), order.end(), [](auto* a, auto* b) {
        return a->transitions.size() > b->transitions.size();
    });
    std::atomic<std::size_t> next{0};
    auto solve = [&] {
        for (auto i=next.fetch_add(1); i<order.size(); i=next.fetch_add(1)) {
            auto& group = *order[i];
            for (const auto& step : group.transitions) {
                budget.check();
                group.add(step.board, step.weight, step.moves, logits, head, budget);
            }
        }
    };
    if (order.size() < 2) {
        solve();
        return;
    }
    auto other = std::async(std::launch::async, solve);
    solve();
    other.get();
}
}
