// Read only private diagrams, board counts and Black's own accepted moves.
#include "belief.cpp"
#include "adaptive.hpp"
#include "black_defense.hpp"
#include "quiet.hpp"

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    initialize();
    Pool belief(false,4000000);
    char op;
    std::string value;
    while (std::cin>>op>>value) {
        if (op=='V') {
            if (fb_observe(&belief,value.c_str(),0)) throw std::runtime_error(belief.error);
        } else if (op=='M') {
            if (fb_move(&belief,value.c_str())) throw std::runtime_error(belief.error);
        } else if (op=='N') {
            if (belief.states.size()!=std::stoul(value)) throw std::logic_error("private replay count mismatch");
        } else { throw std::invalid_argument("unknown contract event"); }
    }
    std::cout<<quiet_defense::probe(belief,"d4e4",481230001,argv[1],5).json()<<std::endl;
}
