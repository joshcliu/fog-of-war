#pragma once
#include "geometry.hpp"
#include "weights.hpp"
#include <numeric>

namespace king_horizon {
inline std::array<double,4> forecast(const Features& white, const Features& black) {
    auto attack_score=[](const Features& features) {
        return std::inner_product(features.begin(),features.end(),weights.begin(),0.);
    };
    std::array<double,4> p{0.,attack_score(white),attack_score(black),
                           weights[width]+white[3]*weights[width+1]+white[4]*weights[width+2]};
    double largest=*std::max_element(p.begin(),p.end()), total=0.;
    for(auto& v:p) { v=std::exp(v-largest); total+=v; }
    for(auto& v:p) v/=total;
    return p;
}

inline double adjust(const State& parent,const Position& before,const State& child,double ordinary) {
    Position after(child);
    auto p=forecast(features(parent,before,child,after,true),features(parent,before,child,after,false));
    return p[1]-p[2]+p[0]*ordinary;
}
}

