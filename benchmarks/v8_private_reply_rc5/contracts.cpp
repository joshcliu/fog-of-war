#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>

int main() {
    using namespace obscuro;
    // Two indistinguishable boards prefer opposite replies. Conditioning on
    // their common private information picks the same reply on both boards.
    std::vector<SightingRow> rows{
        {0,"history","a,b","fog",.8,{0.,1.}},
        {1,"history","a,b","fog",.2,{1.,0.}},
        {1,"other-history","a,b","fog",.3,{1.,0.}},
        {0,"history","c,d","fog",.4,{1.,0.}},
    };
    auto a=price_sightings(rows,true);
    assert(a[0].after==1 && a[1].after==1 && a[2].after==0 && a[3].after==0);
    for(const auto& r:a)assert(r.before==r.after && r.delta==0.);
    rows[1].view="revealed";
    a=price_sightings(rows,true);
    auto original=price_sightings(rows);
    assert(a[0].after==1 && a[1].after==0 && a[1].before==1 && a[1].delta>0.);
    for(size_t i=0;i<2;++i)assert(a[i].before==original[i].before && a[i].after==original[i].after && a[i].delta==original[i].delta);
    std::swap(rows[0],rows[1]);
    a=price_sightings(rows,true);
    assert(a[0].after==0 && a[1].after==1);
}
