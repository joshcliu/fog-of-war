// Opt-in clock allocation. Policy arithmetic is separate from wall-clock reads.
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace obscuro {
inline double adaptive_turn_allowance(double remaining, double increment) {
    if (!std::isfinite(remaining) || !std::isfinite(increment) || remaining < 0 || increment < 0)
        throw std::runtime_error("Invalid adaptive clock");
    const double reserve = std::min(.35, std::max(.015, .15 * remaining));
    return std::min(std::max(0., remaining - reserve), increment + remaining / 60.);
}
struct SearchTimeWindow { double available, finish_reserve, loop_seconds; };
inline SearchTimeWindow adaptive_search_window(double now, double deadline) {
    if (!std::isfinite(now) || !std::isfinite(deadline))
        throw std::runtime_error("Adaptive search needs a finite deadline");
    const double left = std::max(0., deadline - now);
    const double finish = std::min(.05, .1 * left);
    // The existing settle phase takes 10% of the loop target. Budget both,
    // leaving an additional margin inside the controller's return reserve.
    return {left, finish, std::max(0., left - finish) / 1.1};
}
}
