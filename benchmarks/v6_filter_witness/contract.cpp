#include "belief.cpp"
#include <cassert>
#include <iostream>

int main() {
    initialize();
    Pool p(true,100);
    State start=p.states.front();
    const auto view=observation(start,true);
    WitnessProbe hit;
    assert(fb_observe(&p,view.c_str(),0.,&hit)==0 && hit.candidate==1 && hit.board==start);
    WitnessProbe none;
    const auto impossible=std::string(64,'-');
    assert(fb_observe(&p,impossible.c_str(),0.,&none)!=0 && p.error=="empty" && !none.candidate);
    Pool late(true,100);
    State drawn=start;drawn.halfmove=100;
    late.states={drawn,start};
    WitnessProbe delayed;
    assert(fb_observe(&late,view.c_str(),0.,&delayed)==0 && delayed.candidate==2);
    Pool interrupted(true,100);
    interrupted.states.assign(5000,start);
    WitnessProbe partial;
    assert(fb_observe(&interrupted,view.c_str(),1e-12,&partial)!=0 && interrupted.error=="deadline");
    assert(partial.candidate==1 && !interrupted.started && interrupted.states.size()==5000);
    // Several hidden black arrangements give the same initial white view.
    // The bottom-k filter may drop the very board that signaled existence.
    Pool overflow(true,1);
    State different=start;different.erase(57);different.put(40,1,false);
    assert(observation(different,true)==view);
    bool dropped=false;
    for(unsigned seed=0;seed<64 && !dropped;seed++){
        overflow.states={start,different};overflow.started=false;overflow.pending=false;
        overflow.overflow_seed=seed;overflow.overflow_updates=0;
        overflow.overflow_sample=1;overflow.spare_limit=1;
        WitnessProbe w;
        assert(fb_observe(&overflow,view.c_str(),0.,&w)==0 && w.candidate==1 && w.board==start);
        assert(overflow.states.size()==1 && overflow.spare_boards.size()==1);
        dropped=!(overflow.states.front()==w.board);
    }
    assert(dropped);
    std::cout<<"Exact and late hit, contradictory next view, interrupted update after hit, and overflow eviction passed.\n";
}
