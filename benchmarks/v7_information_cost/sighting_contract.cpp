#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>

int main() {
    initialize();
    for (bool white : {false,true}) {
        auto old = std::string(64,'?');
        auto view = old;
        view[10] = view[11] = white ? 'B' : 'b';
        view[12] = white ? 'R' : 'r';
        view[20] = white ? 'q' : 'Q';
        std::vector<Move> moves = {{10,20},{11,20},{12,20},{12,21}};
        auto select = [&] {return obscuro::sighting_captures(old,view,moves,white);};
        assert(select() == (std::vector<size_t>{0,1}));
        old[20] = view[20];
        assert(select().empty());
        old[20] = '-'; view[21] = white ? 'k' : 'K';
        assert(select().empty());
        view[21] = '?'; view[20] = white ? 'n' : 'N';
        assert(select().empty());
        view[20] = '?';
        assert(select().empty());
    }
    obscuro::Info info({false,1}, {{0,1},{0,2}});
    info.rm = obscuro::PRM(2,0);
    info.sighting = std::make_unique<obscuro::Info::SightingModel>();
    info.sighting->captures = {1};
    info.mix_sighting();
    obscuro::PRM reference(2,0);
    for(int i=0;i<12;++i){
        assert(std::abs(info.rm.strategy[0] - .75*reference.strategy[0]) < 1e-12);
        assert(std::abs(info.rm.strategy[1] - (.25+.75*reference.strategy[1])) < 1e-12);
        assert(info.sighting->residual == reference.strategy);
        obscuro::Vec u = i<7 ? obscuro::Vec{1.,0.} : obscuro::Vec{0.,2.};
        info.learn(u);
        reference.observe(u);
    }
    assert(info.rm.strategy[1] > .25);
}
