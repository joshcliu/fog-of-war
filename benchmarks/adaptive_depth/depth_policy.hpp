#pragma once
#include <cmath>
#include <stdexcept>

namespace obscuro {
// Choose once per turn, before evaluator workers run. Thresholds are locked
// before game outcomes; retained tree values are not recomputed on a change.
inline int clock_eval_depth(bool enabled, double remaining) {
    if (!std::isfinite(remaining) || remaining < 0)
        throw std::invalid_argument("Invalid remaining clock for depth policy");
    if (!enabled) return 1;
    if (remaining >= 120.) return 4;
    if (remaining >= 40.) return 2;
    return 1;
}
}
