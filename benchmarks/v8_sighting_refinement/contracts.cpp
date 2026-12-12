#include <cassert>
#include <cmath>
#include "budget.hpp"
int main(){
    assert(sighting_refinement_budget(false,1,0,180.,180.)==0.);
    assert(sighting_refinement_budget(true,0,0,180.,180.)==0.);
    assert(sighting_refinement_budget(true,1,4,180.,180.)==0.);
    assert(sighting_refinement_budget(true,1,0,45.,180.)==0.);
    assert(sighting_refinement_budget(true,1,0,150.,.9)==0.);
    assert(sighting_refinement_budget(true,3,0,150.,1.125)==.125);
    assert(sighting_refinement_budget(true,3,0,97.5,80.)==.125);
    assert(sighting_refinement_budget(true,3,0,180.,180.)==.25);
}
