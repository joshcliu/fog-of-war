#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace obscuro {
// A search-loop ceiling, not a total move deadline. The existing controller
// still budgets belief construction, reserves time and supplies a hard stop.
inline double clock_search_request(bool enabled, double ceiling,
                                   double remaining, double increment) {
    if (!enabled) return ceiling;
    if (!std::isfinite(ceiling) || ceiling <= 0 ||
        !std::isfinite(remaining) || remaining < 0 ||
        !std::isfinite(increment) || increment < 0)
        throw std::invalid_argument("Invalid clock-policy input");
    return std::min({ceiling, 4.0,
        std::max(0.1, 0.5 * increment + std::max(0.0, remaining - 20.0) / 100.0)});
}
}
