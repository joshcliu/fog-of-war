#include "belief.cpp"
#include "private_features.hpp"
#include <iomanip>
#include <iostream>

int main(int argc,char** argv) {
    if (argc!=2) return 2;
    initialize();
    policy::Table table;
    if (!table.load(argv[1])) return 3;
    std::cout<<std::setprecision(9);
    std::string id,turn;
    bool actor=false;
    while (std::cin>>id>>actor) {
        move_memory::History memory;
        State world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        int plies=0;
        while (std::cin>>turn && turn!="END") {
            std::string black,played;
            if (!(std::cin>>black>>played)) throw std::runtime_error("Partial archive row");
            if (turn!=observation(world,true) || black!=observation(world,false))
                throw std::runtime_error("Private transcript disagrees with referee: "+id+" "+std::to_string(plies));
            std::vector<Move> menu;
            moves(world,world.turn,[&](Move m){menu.push_back(m);});
            Move actual=parse_move(played);
            auto where=std::find_if(menu.begin(),menu.end(),[&](Move m){return move_memory::same(m,actual);});
            if (where==menu.end()) throw std::runtime_error("Played move missing: "+id);
            if (actor==world.turn) {
                if (world.fullmove>10 && menu.size()>1) {
                    auto features=move_memory::describe(actor?turn:black,actor,world.fullmove,menu,memory,table);
                    std::cout<<id<<' '<<world.fullmove<<' '<<(where-menu.begin());
                    for (const auto& x:features) std::cout<<' '<<x.probability<<' '<<x.mask;
                    std::cout<<'\n';
                }
                memory.record(actual);
            }
            world=apply(world,actual);
            ++plies;
        }
        if (!plies || turn!="END") throw std::runtime_error("Incomplete game: "+id);
    }
}
