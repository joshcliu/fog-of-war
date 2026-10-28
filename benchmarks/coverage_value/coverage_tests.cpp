// Pure support-inspection tests: no engine instances, searches, or matches.
// Build with -I pointing at the isolated native snapshot used by the study.
#include "belief.cpp"
#include "coverage.hpp"

using namespace obscuro;

namespace {
void expect(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}

State state(unsigned id) {
    // Synthetic identity keys only; legality and terminal values are irrelevant
    // to support membership. Use fullmove to distinguish more than 256 keys.
    State result;
    result.fullmove = int(id) + 1;
    return result;
}

using States = std::unordered_set<State, Hash>;

void expect_noop(const SmallBeliefCoverage& result, const std::string& context) {
    expect(!result.eligible && result.distinct_states == 0 &&
           result.covered_states == 0 && result.missing_indices.empty(), context);
}

void duplicate_carried_entries() {
    const std::vector<State> pool{state(0), state(1), state(2)};
    const std::vector<State> carried{state(0), state(0), state(0), state(0)};
    const auto original_pool = pool;
    const auto original_carried = carried;
    const States represented(carried.begin(), carried.end());
    auto result = small_belief_coverage(pool, represented, 256, true, false);
    expect(result.eligible && result.distinct_states == 3 &&
           result.covered_states == 1, "Duplicate roots must not inflate coverage");
    expect(result.missing_indices == std::vector<size_t>({1, 2}),
           "All missing distinct states must be identified despite surplus roots");
    expect(pool == original_pool && carried == original_carried && represented.size() == 1,
           "Inspection must preserve its input states and represented set");
}

void outside_pool_states() {
    const std::vector<State> pool{state(0), state(1), state(2)};
    const States represented{state(0), state(10), state(11), state(12)};
    auto result = small_belief_coverage(pool, represented, 256, true, false);
    expect(result.covered_states == 1 &&
           result.missing_indices == std::vector<size_t>({1, 2}),
           "Carried states outside the current Pool must not count as coverage");
}

void complete_coverage() {
    const std::vector<State> pool{state(0), state(1), state(2)};
    const States represented{state(0), state(1), state(2), state(10)};
    auto result = small_belief_coverage(pool, represented, 256, true, false);
    expect(result.eligible && result.distinct_states == 3 &&
           result.covered_states == 3 && result.missing_indices.empty(),
           "A fully covered belief requires no additions");
}

void duplicate_pool_entries() {
    const std::vector<State> pool{state(0), state(1), state(1), state(2), state(0)};
    auto result = small_belief_coverage(pool, States{state(0)}, 256, true, false);
    expect(result.distinct_states == 3 && result.covered_states == 1 &&
           result.missing_indices == std::vector<size_t>({1, 3}),
           "Missing indices must identify distinct states, using their first index");
}

void disabled_and_alternate_sampling() {
    const std::vector<State> pool{state(0), state(1)};
    const double expired = now() - 1.;
    expect_noop(small_belief_coverage(pool, {}, 256, false, false, expired),
                "Disabled mode must be a no-op even after the deadline");
    expect_noop(small_belief_coverage(pool, {}, 256, true, true, expired),
                "Alternate sampling must be a no-op even after the deadline");
}

void hard_cap_and_clock_budget() {
    std::vector<State> pool;
    for (unsigned i = 0; i < 256; ++i) pool.push_back(state(i));
    auto result = small_belief_coverage(pool, {}, 256, true, false);
    expect(result.eligible && result.distinct_states == 256 &&
           result.missing_indices.size() == 256, "The 256-state boundary is eligible");
    const double expired = now() - 1.;
    expect_noop(small_belief_coverage(pool, {}, 255, true, false, expired),
                "The effective construction budget must bound eligibility");
    pool.push_back(state(256));
    expect_noop(small_belief_coverage(pool, {}, 1000, true, false, expired),
                "A larger requested target must not bypass the 256-state cap");
    const std::vector<State> tiny{state(0), state(1)};
    expect_noop(small_belief_coverage(tiny, {}, 1, true, false, expired),
                "A reduced low-clock target must disable oversized repairs");
    expect_noop(small_belief_coverage(tiny, {}, 0, true, false, expired),
                "A zero construction target must disable repairs");
}

void deadlines_and_empty_input() {
    const double expired = now() - 1.;
    bool threw = false;
    try {
        (void)small_belief_coverage({state(0)}, {}, 256, true, false, expired);
    } catch (const Deadline&) {
        threw = true;
    }
    expect(threw, "An eligible repair must honor an expired deadline");
    expect_noop(small_belief_coverage({}, {}, 256, true, false, expired),
                "An empty Pool must not be treated as a repairable belief");
}

void exact_state_identity() {
    State original = state(0), promoted = original;
    promoted.promoted = bit(0);
    auto result = small_belief_coverage({original, promoted}, States{original},
                                       256, true, false);
    expect(result.distinct_states == 2 && result.covered_states == 1 &&
           result.missing_indices == std::vector<size_t>({1}),
           "Coverage must use full State equality, including promoted metadata");
}
}  // namespace

int main() {
    try {
        duplicate_carried_entries();
        outside_pool_states();
        complete_coverage();
        duplicate_pool_entries();
        disabled_and_alternate_sampling();
        hard_cap_and_clock_budget();
        deadlines_and_empty_input();
        exact_state_identity();
        std::cout << "8 small-belief coverage test groups passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
