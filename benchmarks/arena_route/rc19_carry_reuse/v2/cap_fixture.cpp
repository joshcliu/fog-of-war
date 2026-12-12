#include "belief.cpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include "cap_session.hpp"
int main(int argc,char** argv){
    assert(argc==2);
    std::ofstream out(argv[1]);out<<"1 0 300000\n2 0 400000\n2 1 410000\n";out.close();
    setenv("FOW_CARRY_BENCH","1",1);setenv("FOW_CAP_SCHEDULE",argv[1],1);setenv("FOW_CAP_WITNESS","1",1);
    CapSession c;
    assert(c.capacity(1,0,1,4000000)==300000);
    assert(c.capacity(2,0,1,4000000)==400000);
    assert(c.capacity(2,1,1,4000000)==410000);
    bool ended=false;try{c.capacity(3,0,1,4000000);}catch(const std::exception&){ended=true;}assert(ended);
    CapSession misaligned;bool bad=false;try{misaligned.capacity(2,0,1,4000000);}catch(const std::exception&){bad=true;}assert(bad);
    initialize();Pool p(true,4000000);
    State a=from_fen("8/5k2/8/8/8/8/5K2/8 w - - 0 1");
    State b=a;b.halfmove=1;p.states={a,b};p.weights={.25f,.75f};
    auto base=c.witness(p);std::swap(p.states[0],p.states[1]);assert(base!=c.witness(p));
    std::swap(p.states[0],p.states[1]);assert(c.witness(p)==base);
    std::swap(p.weights[0],p.weights[1]);assert(c.witness(p)!=base);
    unsetenv("FOW_CARRY_BENCH");CapSession disabled;assert(disabled.capacity(91,4,123,900)==123);
    std::cout<<"Ordered boards, exact float weights, schedule mapping and off switch passed\n";
}
