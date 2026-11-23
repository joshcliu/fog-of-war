#include <iostream>
#include "belief.cpp"

// Postgame oracle. The following operation is never linked into the player.
int main() {
    initialize();
    std::string line;
    while (std::getline(std::cin,line)) {
        State s=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        std::istringstream in(line);
        std::string action, actual_view;
        while (in>>action>>actual_view) {
            const bool receiver=!s.turn;
            const State next=::apply(s,parse_move(action));
            if (observation(next,receiver)!=actual_view) return 2;
            size_t count=0;
            bool found=false;
            moves(s,s.turn,[&](Move a){
                found |= uci(a)==action;
                count += observation(::apply(s,a),receiver)==actual_view;
            });
            if (!found || !count) return 3;
            std::cout<<count<<" ";
            s=next;
        }
        std::cout<<"\n";
    }
}
