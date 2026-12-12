// Each five-turn window has one optional two-second refinement.
#pragma once
#include <algorithm>
#include <array>
#include <vector>
#include <utility>

struct OpeningRefinement {
    enum class Mode { off, responsive, scheduled };
    Mode mode = Mode::off;
    std::array<bool, 3> spent{};
    int turn = 0;
    double bank = 0;
    double belief_seconds = 0;

    bool eligible(double construction_seconds) const {
        return mode != Mode::off && turn >= 6 && turn <= 20
            && !spent[(turn - 6) / 5] && bank - belief_seconds - construction_seconds >= 60.;
    }

    static std::pair<int, double> leader(const std::vector<double>& policy) {
        int best = -1;
        double first = -1., second = 0.;
        for (size_t i = 0; i < policy.size(); ++i) {
            if (policy[i] > first) {
                second = std::max(0., first);
                first = policy[i];
                best = static_cast<int>(i);
            } else if (policy[i] > second) {
                second = policy[i];
            }
        }
        return {best, first - second};
    }

    bool grant(bool changed, double gap) {
        const int offset = (turn - 6) % 5;
        const bool use = mode == Mode::scheduled ? offset >= 2
            : (changed || gap <= .25 || offset == 4);
        if (use) spent[(turn - 6) / 5] = true;
        return use;
    }
};
