#include "belief.cpp"
#include "reply_hazard.hpp"
#include <iostream>

int main(int argc,char** argv) {
    if (argc!=2 && !(argc==3 && std::string(argv[2])=="--history")) return 2;
    initialize();
    policy::Table table;
    if (!table.load(argv[1])) throw std::runtime_error("cannot load frozen move model");
    std::string action, view, id;
    int seat,ply=0;
    State world,previous;
    Move last{};
    while (std::cin>>action) {
        if (action=="GAME") {
            std::cin>>id>>seat;
            world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
            ply=0;
            continue;
        }
        std::cin>>view;
        if (observation(world,world.turn)!=view)
            throw std::runtime_error("private view mismatch "+id+" ply "+std::to_string(ply));
        Move chosen{};
        bool found=false;
        moves(world,world.turn,[&](Move move){
            if (uci(move)==action){chosen=move;found=true;}
        });
        if (!found) throw std::runtime_error("missing legal action "+action);
        if (world.turn==bool(seat)) {
            auto r=reply_hazard(world,table,&chosen);
            if (r.group>=0) {
                std::cout<<id<<' '<<ply<<' '<<r.group<<' '<<r.legal<<' '<<r.bad
                    <<' '<<r.model<<' '<<int(r.recorded_bad);
                if (argc==3) {
                    bool side=world.turn;
                    int men=__builtin_popcountll(world.colors[side]);
                    U attackers=world.colors[!side];
                    double exposed=double(__builtin_popcountll(visible(world,side)&attackers)) /
                                   std::max(1,__builtin_popcountll(attackers));
                    bool captured=false, seen_checker=false;
                    if (ply>0) {
                        captured=__builtin_popcountll(previous.colors[side])>men;
                        U seen=visible(previous,side)&previous.colors[!side];
                        auto shift_seen=[&](int from,int to) {
                            bool seen_from=seen&bit(from);
                            seen&=~(bit(from)|bit(to));
                            if(seen_from) seen|=bit(to);
                        };
                        shift_seen(last.from,last.to);
                        if (previous.kind(last.from)==5 && std::abs(last.to-last.from)==2)
                            shift_seen((previous.turn?0:56)+(last.to>last.from?7:0),(last.from+last.to)/2);
                        seen_checker=known_attack(world,__builtin_ctzll(world.pieces[5]&world.colors[side]),!side,seen);
                    }
                    std::cout<<' '<<captured<<' '<<seen_checker<<' '<<exposed<<' '<<men-1;
                }
                std::cout<<'\n';
            }
        }
        previous=world; last=chosen; world=::apply(world,chosen); ++ply;
    }
}
