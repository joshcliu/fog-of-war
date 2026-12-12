#include "belief.cpp"
#include "search.hpp"
#include <iostream>
using namespace obscuro;
int main(){
    std::vector<Search::PanelRow> rows{{0,"same",{-.8,.9}},{0,"same",{.9,-.8}},
                                       {1,"same",{.25,.25}},{1,"same",{.25,.25}}};
    if(std::abs(Search::panel_margin(rows,2)-.20)>1e-9)throw std::logic_error("shared defender reply");
    rows[1].key="distinct";
    if(std::abs(Search::panel_margin(rows,2)-1.05)>1e-9)throw std::logic_error("visible split");
    rows={{0,"terminal",{-1.}},{1,"terminal",{1.}}};
    if(Search::panel_margin(rows,1)!=2.)throw std::logic_error("exact terminal");
    std::cout<<"shared reply, distinct defender sighting and terminal orientation passed\n";
}
