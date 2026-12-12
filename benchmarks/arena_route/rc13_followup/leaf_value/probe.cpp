#include "belief.cpp"
#include "runtime.hpp"

int main(int argc,char** argv) {
    if(argc!=2) return 2;
    ::initialize();
    setenv("FOW_EVAL_COMMAND","evalmoves",1);
    obscuro::Evaluator engine(argv[1]);
    std::string word,id,white,black;
    int ply=0;
    State world;
    std::cout<<std::setprecision(15);
    while(std::cin>>word) {
        if(word=="GAME"){
            std::cin>>id;
            world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
            ply=0;continue;
        }
        std::cin>>white>>black;
        if(observation(world,true)!=white || observation(world,false)!=black) {
            std::cerr<<"private replay mismatch "<<id<<' '<<ply<<'\n';return 3;
        }
        bool ok=false; Move selected{};
        moves(world,world.turn,[&](Move m){if(uci(m)==word){selected=m;ok=true;}});
        if(!ok) return 4;
        State child=::apply(world,selected);
        ++ply;
        if((ply==30 || ply==31 || ply==58 || ply==59 || ply==86 || ply==87) &&
            !obscuro::terminal(world) && !obscuro::terminal(child) &&
            child.pieces[5] && __builtin_popcountll(child.pieces[5])==2) {
            bool quiet=true;
            for(bool side:{false,true}) if(attacked(child,__builtin_ctzll(child.pieces[5]&child.colors[side]),!side))
                quiet=false;
            if(quiet) {
                double sf=engine.children(world,{selected},{child})[0];
                std::cout<<id<<' '<<ply<<' '<<sf;
                for(double x:obscuro::fog_features(child,sf)) std::cout<<' '<<x;
                std::cout<<'\n';
            }
        }
        world=child;
    }
}
