// Standalone contract checks; run only under the remote study's compute lock.
#include "value_scale.hpp"
#include <cmath>
#include <cstring>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
struct Leaf {
    bool terminal;
    double value;
};
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
bool same_bits(double first, double second) {
    return std::memcmp(&first, &second, sizeof(double)) == 0;
}

void disabled_contract() {
    // Compare the disabled path to the incumbent's exact assignment, including
    // signed zero. Omitting the flag must be identical to explicit false.
    for (bool me : {false, true}) {
        for (double raw : {-1., -.8, -.125, -0., 0., .125, .8, 1.}) {
            const double incumbent = raw * (me ? 1 : -1);
            Leaf explicit_off{false, 42.}, default_off{false, -42.};
            obscuro::assign_search_leaf_value(explicit_off, raw, me, false);
            obscuro::assign_search_leaf_value(default_off, raw, me);
            require(same_bits(explicit_off.value, incumbent), "Disabled value changed");
            require(same_bits(default_off.value, incumbent), "Feature is not disabled by default");
        }
    }
}

void exact_outcomes() {
    // An exact Fog of War outcome takes precedence over any heuristic value,
    // including a contradictory or nonfinite result and a repetition draw.
    for (bool enabled : {false, true}) {
        for (bool me : {false, true}) {
            for (double outcome : {-1., -0., 0., 1.}) {
                for (double raw : {-1., .7, 1., std::numeric_limits<double>::quiet_NaN()}) {
                    Leaf terminal{true, outcome};
                    obscuro::assign_search_leaf_value(terminal, raw, me, enabled);
                    require(same_bits(terminal.value, outcome), "Exact terminal value changed");
                }
            }
        }
    }
}

void heuristic_contract() {
    for (bool me : {false, true}) {
        Leaf positive{false, 0.}, negative{false, 0.};
        obscuro::assign_search_leaf_value(positive, .8, me, true);
        obscuro::assign_search_leaf_value(negative, -.8, me, true);
        require(positive.value == (me ? .4 : -.4), "Positive score has incorrect perspective or scale");
        require(negative.value == -positive.value, "Color/value symmetry failed");

        // A Stockfish mate score saturates at +/-1 but remains provisional
        // unless the native terminal check, rather than Stockfish, proved it.
        for (double raw : {-1., 1.}) {
            Leaf provisional_mate{false, 0.};
            obscuro::assign_search_leaf_value(provisional_mate, raw, me, true);
            require(std::abs(provisional_mate.value) == .5, "Nonterminal mate score was treated as proven");
        }
        for (double raw : {-0., 0.}) {
            const double original_zero = raw * (me ? 1 : -1);
            require(same_bits(obscuro::search_leaf_value(raw, me, true), original_zero), "Zero changed");
        }
        for (int i = -1000; i <= 1000; ++i) {
            const double value = obscuro::search_leaf_value(i / 1000., me, true);
            require(std::isfinite(value) && value >= -.5 && value <= .5,
                    "Heuristic escaped its declared bounds");
        }
    }
}

void raw_assignment_and_backup() {
    Leaf leaf{false, 123.};
    const double raw_cached_value = .8;
    obscuro::assign_search_leaf_value(leaf, raw_cached_value, true, true);
    require(leaf.value == .4, "Initial raw assignment failed");
    obscuro::assign_search_leaf_value(leaf, raw_cached_value, true, true);
    require(leaf.value == .4 && raw_cached_value == .8,
            "Reassignment compounded the scale or modified the cache");

    // Correct integration backs up already-assigned values unchanged. A
    // 50/50 mixture of certain loss and a +.8 heuristic is -.3, not -.05
    // (which would also shrink the terminal) and not -.15 (a second scaling).
    Leaf terminal{true, -1.};
    obscuro::assign_search_leaf_value(terminal, 1., true, true);
    const double expected_value = .5 * terminal.value + .5 * leaf.value;
    require(std::abs(expected_value + .3) < 1e-12, "Mixed terminal/heuristic backup has wrong scale");
}
} // namespace

int main() {
    try {
        disabled_contract();
        exact_outcomes();
        heuristic_contract();
        raw_assignment_and_backup();
        std::cout << "Disabled parity, exact outcomes, perspectives, bounds and raw-only assignment passed\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
