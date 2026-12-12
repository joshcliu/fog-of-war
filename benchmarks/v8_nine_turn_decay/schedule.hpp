#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdlib>
#include <stdexcept>
#include <string>

namespace obscuro {
enum class BoardSchedule { off, gradual64, step64, step256 };

inline BoardSchedule read_board_schedule() {
    const char* raw = std::getenv("FOGITOS_NINE_TURN_ROOTS");
    const std::string name = raw ? raw : "off";
    if (name == "off") return BoardSchedule::off;
    if (name == "gradual64") return BoardSchedule::gradual64;
    if (name == "step64") return BoardSchedule::step64;
    if (name == "step256") return BoardSchedule::step256;
    throw std::runtime_error("invalid nine-turn root schedule");
}

inline size_t board_goal(BoardSchedule schedule, size_t turn, size_t anchor, size_t available) {
    if (turn <= 9) return available;
    size_t target = 64;
    if (schedule == BoardSchedule::step256) target = 256;
    else if (schedule == BoardSchedule::gradual64 && turn < 30) {
        const double fraction = (30. - turn) / 21.;
        const double ratio = double(std::max<size_t>(anchor, 64)) / 64.;
        target = static_cast<size_t>(std::llround(64. * std::pow(ratio, fraction)));
    }
    return std::min(available, target);
}
}
