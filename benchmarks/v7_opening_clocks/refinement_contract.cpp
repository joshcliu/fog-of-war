#include <cassert>
#include "private_margin.hpp"

int main() {
    using Clock = OpeningRefinement;
    assert(Clock::leader({.4, .55, .05}).first == 1);
    assert(Clock::leader({.5, .5}).second == 0.);
    assert(Clock::leader({1.}).second == 1.);
    for(auto mode : {Clock::Mode::responsive, Clock::Mode::scheduled}) {
        Clock clock;
        clock.mode=mode; clock.bank=90.; clock.belief_seconds=2.;
        for(int turn=1;turn<=21;++turn) {
            clock.turn=turn;
            assert(!clock.eligible(29.));
            if(!clock.eligible(1.)) continue;
            assert(turn>=6 && turn<=20);
            const bool grant=clock.grant(false, turn==6 ? .2 : .8);
            const bool expected=mode==Clock::Mode::responsive
                ? (turn==6 || turn==15 || turn==20) : (turn==8 || turn==13 || turn==18);
            assert(grant==expected);
            if(grant) assert(!clock.eligible(1.));
        }
        for(bool used:clock.spent)assert(used);
    }
    Clock clock;clock.mode=Clock::Mode::responsive;clock.turn=6;clock.bank=59.;
    assert(!clock.eligible(0.));clock.bank=80.;
    assert(clock.eligible(0.) && clock.grant(true,.99));
}
