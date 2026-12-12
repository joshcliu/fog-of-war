#pragma once
#include <algorithm>
#include <cmath>
#include <utility>

// Closest risk supported by an independent draw from the retained belief.
inline double risk_estimate(double native, unsigned hits, unsigned draws, bool census) {
    const double p = double(hits) / draws;
    if (census) return p;
    constexpr double z = 1.959963984540054;
    const double scale = 1.0 + z*z/draws;
    const double middle = (p + z*z/(2*draws))/scale;
    const double width = z*std::sqrt((p*(1-p) + z*z/(4*draws))/draws)/scale;
    return std::clamp(native, std::max(0., middle-width), std::min(1., middle+width));
}
inline double repriced(double risk, double survival_value) {
    return (1-risk)*survival_value - risk;
}
