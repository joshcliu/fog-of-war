#include "belief.cpp"
#include "runtime.hpp"

int main() {
    initialize();
    std::string word,id,white,black,alt;
    State world;
    int ply=0;
    while(std::cin>>word) {
        if(word=="GAME"){std::cin>>id;world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");ply=0;continue;}
        std::cin>>white>>black>>alt;
        if(observation(world,true)!=white || observation(world,false)!=black) return 3;
        auto find=[&](const std::string &s){
            bool found=false;Move selected{};
            moves(world,world.turn,[&](Move m){if(uci(m)==s){selected=m;found=true;}});
            if(!found)throw std::runtime_error(id+" unknown action "+s);
            return selected;
        };
        auto lost=[&](const State &b){
            U own_king=b.colors[!b.turn]&b.pieces[5],opponent_king=b.colors[b.turn]&b.pieces[5];
            return own_king && opponent_king && attacked(b,__builtin_ctzll(own_king),b.turn);
        };
        auto child=::apply(world,find(word));
        if(alt!="-")std::cout<<id<<' '<<ply<<' '<<lost(::apply(world,find(alt)))<<' '<<lost(child)<<'\n';
        world=child;++ply;
    }
}
