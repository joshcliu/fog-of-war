// Prints the terms of fog_value.hpp for the positions of probe.cpp (same games, same order), to compare with the fit's.
#include "belief.cpp"
#include "runtime.hpp"
int main(int argc,char** argv){
    ::initialize();std::string word,white,black;int game=0,ply=0;State world;bool skip=false;std::cout<<std::setprecision(9);
    while(std::cin>>word){
        if(word=="GAME"){std::cin>>game;world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");ply=0;skip=false;continue;}
        std::cin>>white>>black;if(skip)continue;
        bool ok=false;Move sel{};moves(world,world.turn,[&](Move m){if(uci(m)==word){sel=m;ok=true;}});
        if(!ok){skip=true;continue;}
        State child=::apply(world,sel);ply++;
        if(ply>=6&&!obscuro::terminal(world)&&!obscuro::terminal(child)&&__builtin_popcountll(child.pieces[5])==2){
            std::cout<<game<<' '<<ply;for(double x:obscuro::fog_value_terms(child,.37))std::cout<<' '<<x;
            std::cout<<' '<<obscuro::fog_value(child,true,.37,1.,1,false)<<' '<<obscuro::fog_value(child,false,.37,1.,1,false)<<'\n';
        }
        world=child;
    }
}
