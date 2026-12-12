#pragma once
#include <algorithm>

// Use the November 24 bank schedule, scaled to a quarter-second maximum.
// Keep a second beyond the extra work for publishing the current policy.
inline double sighting_refinement_budget(bool enabled, int directed, int rounds,
                                        double remaining, double slack) {
    if (!enabled || !directed || rounds != 0) return 0.;
    return std::min(.25 * std::clamp((remaining - 45.) / 105., 0., 1.),
                    std::max(0., slack - 1.));
}
