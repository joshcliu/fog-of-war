// Additional wall time bought by a healthy clock. Budgets are in seconds.
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>

namespace fogitos_timing {
struct Allocation {
    double current = 0;
    double next = 0;
};

inline Allocation allocate(const std::string& policy, bool eligible, double bank,
                           double deadlineSlack, size_t reused, size_t prepared) {
    if (!eligible) return {};
    const double bankAllowance = std::clamp((bank - 45.) / 105., 0., 1.);
    const double budget = std::min(bankAllowance, std::max(0., deadlineSlack));
    double nextShare;
    if (policy == "current") nextShare = 0.;
    else if (policy == "next") nextShare = 1.;
    else if (policy == "adaptive") nextShare = (reused + 1.) / (prepared + 2.);
    else throw std::invalid_argument("unknown allocation");
    return {budget * (1. - nextShare), budget * nextShare};
}
}
