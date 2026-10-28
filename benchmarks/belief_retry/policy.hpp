#pragma once
#include <algorithm>
namespace obscuro {
// This changes one retry, not the initial enumeration or outer-search budget.
inline double belief_retry_budget(bool enabled,double hard_left,double turn_left) {
    const double legacy=std::max(.001,std::min(.05,hard_left));
    if(!enabled || turn_left<1.5)return legacy;
    return std::max(.001,std::min(.5,hard_left));
}
}
