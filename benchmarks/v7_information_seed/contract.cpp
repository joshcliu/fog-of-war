#include <algorithm>
#include <cassert>
#include <stdexcept>
#include <vector>
using Vec = std::vector<double>;
#include "initial_policy.hpp"

int main() {
    InformationSeed mixed(2), reversed(2), tied(2), unanimous(2);
    mixed.add({1., 0.}, .05); mixed.add({0., 1.}, .95);
    reversed.add({0., 1.}, .95); reversed.add({1., 0.}, .05);
    assert(mixed.leader() == 1 && reversed.leader() == 1);
    tied.add({.8, .1}, .5); tied.add({.1, .8}, .5); assert(tied.leader() == -1);
    unanimous.add({.1, .2}, .5); unanimous.add({.3, .8}, .5); assert(unanimous.leader() == -1);
    InformationSeed magnitude(2);
    magnitude.add({.1, 0.}, .7); magnitude.add({-1., 1.}, .3);
    assert(magnitude.leader() == 1);
}
