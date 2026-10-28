// Opt-in support inspection for the bounded small-belief coverage experiment.
// Include after belief.cpp, as for the other native runtime headers.
#pragma once
#include "runtime.hpp"

namespace obscuro {

struct SmallBeliefCoverage {
    bool eligible = false;
    size_t distinct_states = 0;
    size_t covered_states = 0;
    // First Pool index for each distinct state absent from represented_actual.
    // These indices preserve Pool order and are not a randomized root sample.
    std::vector<size_t> missing_indices;
};

inline SmallBeliefCoverage small_belief_coverage(
        const std::vector<State>& states,
        const std::unordered_set<State, Hash>& represented_actual,
        size_t min_worlds,
        bool enabled,
        bool alternate_sampling,
        double deadline = infinity) {
    SmallBeliefCoverage result;
    // Reject before touching states or checking time. Disabled/ineligible paths
    // must not introduce RNG calls, additional scans, or deadline exceptions.
    if (!enabled || alternate_sampling || states.empty() ||
            states.size() > std::min(min_worlds, size_t(256)))
        return result;

    check_time(deadline);
    result.eligible = true;
    std::unordered_set<State, Hash> seen;
    seen.reserve(states.size());
    result.missing_indices.reserve(states.size());
    for (size_t i = 0; i < states.size(); ++i) {
        if ((i & 31) == 0) check_time(deadline);
        // Pool normally contains unique states. Keep the helper's coverage
        // contract correct for duplicated checkpoints or synthetic fixtures.
        if (!seen.insert(states[i]).second) continue;
        ++result.distinct_states;
        if (represented_actual.count(states[i])) ++result.covered_states;
        else result.missing_indices.push_back(i);
    }
    check_time(deadline);
    return result;
}

}  // namespace obscuro
