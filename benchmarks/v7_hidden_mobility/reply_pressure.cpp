#include <cmath>
#include <iomanip>
#include <iostream>
#include <map>
#include "belief.cpp"

int main() {
    initialize();
    std::cout<<std::setprecision(12);
    std::string fen,a,b;
    while(std::getline(std::cin,fen) && std::getline(std::cin,a) && std::getline(std::cin,b)) {
        const State s=from_fen(fen);
        const bool us=s.turn;
        std::map<std::string,int> enemy_views;
        bool found_a=false,found_b=false;
        moves(s,us,[&](Move m){
            ++enemy_views[observation(::apply(s,m),!us)];
            found_a |= uci(m)==a; found_b |= uci(m)==b;
        });
        if (!found_a || !found_b) return 2;
        for(const auto& action:{a,b}) {
            const auto m=parse_move(action);
            const auto after=::apply(s,m);
            const U own=after.colors[us]&after.pieces[5], opp=after.colors[!us]&after.pieces[5];
            bool allowed=m.promotion<0 && s.colors[!us]==after.colors[!us] && own && opp &&
                !attacked(after,__builtin_ctzll(own),!us) && !attacked(after,__builtin_ctzll(opp),us) &&
                after.halfmove<100;
            std::map<std::string,unsigned> replies;
            unsigned n=0;
            moves(after,!us,[&](Move reply){
                ++n;
                ++replies[observation(::apply(after,reply),us)];
            });
            double burden=0.;
            for(const auto& [view,count]:replies) burden+=double(count)/n*std::log2(count);
            std::cout<<(allowed && n)<<" "<<observation(after,us)<<" "
                     <<std::log2(enemy_views.at(observation(after,!us)))<<" "<<burden<<"\n";
        }
    }
}
