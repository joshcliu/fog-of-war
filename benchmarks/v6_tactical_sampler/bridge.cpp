#include "sampler.hpp"
extern "C" int tactical_draws(int n,int e,const int* kings,const int* offsets,const int* ids,
                             const int* actions,const double* weights,int width,int draws,int* rows) {
    tactical32::Catalog cat;
    cat.kings.assign(kings,kings+n);cat.action.assign(actions,actions+e);cat.weight.assign(weights,weights+n);
    for(int i=0;i<n;++i)cat.edges.emplace_back(ids+offsets[i],ids+offsets[i+1]);
    int swaps=0;
    for(int d=0;d<draws;++d){
        auto start=rows+d*width;
        std::vector<int> picked(start,start+width);
        swaps+=tactical32::improve(cat,picked);
        std::copy(picked.begin(),picked.end(),start);
    }
    return swaps;
}
