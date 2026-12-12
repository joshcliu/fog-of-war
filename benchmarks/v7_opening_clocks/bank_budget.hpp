#pragma once
#include <algorithm>
#include <cstddef>

struct BankBudget {
    std::size_t turn = 0;
    double bank = 0., belief_seconds = 0.;

    double reserve(std::size_t positions) const {
        constexpr double table[3][3] = /* calibrated reserves */;
        int phase = turn <= 10 ? 0 : turn <= 25 ? 1 : 2;
        int size = positions < 4096 ? 0 : positions < 65536 ? 1 : 2;
        return table[phase][size];
    }

    double extra(double floor, double construction, double base_loop) const {
        if (bank <= floor) return 0.;
        double ordinary_charge = belief_seconds + construction + .25 + 1.1 * base_loop;
        double target = std::min(7., 2. + (bank - floor) / 24.);
        return std::max(0., std::min(target, bank - floor) - ordinary_charge);
    }
};
