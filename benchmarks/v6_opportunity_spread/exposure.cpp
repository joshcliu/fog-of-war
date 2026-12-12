#include "belief.cpp"
#include <iostream>
#include <map>

// Post-game audit. This process receives only the actor's observations and own moves.
int main(int argc,char** argv) {
    if (argc!=2) return 2;
    initialize();
    const bool side=std::string(argv[1])=="white";
    Pool pool(side,100000);
    std::string op,arg;
    while (std::cin>>op>>arg) {
        if (op=="OWN" || op=="VIEW") {
            if (op=="OWN" ? fb_move(&pool,arg.c_str()) : fb_observe(&pool,arg.c_str(),8.)) {
                std::cout<<"STOP "<<pool.error<<"\n";
                return 0;
            }
            continue;
        }
        if (op!="GRADE" || pool.states.empty() || pool.pending || !pool.started) return 3;
        std::map<std::string,size_t> counts;
        size_t forced=0;
        for (const State& s:pool.states) {
            if (s.turn!=side) return 4;
            bool each_bad=true;
            std::vector<std::string> menu;
            moves(s,side,[&](Move m){
                const auto child=apply(s,m);
                const U own_king=child.pieces[5]&child.colors[side];
                const bool loses=(child.pieces[5]&child.colors[!side]) && own_king &&
                                 attacked(child,__builtin_ctzll(own_king),!side);
                counts[uci(m)] += loses;
                menu.push_back(uci(m));
                each_bad &= loses;
            });
            if (menu.size()!=counts.size()) return 5;
            forced += each_bad;
        }
        if (!counts.count(arg)) return 6;
        std::cout<<"OK "<<pool.states.size()<<" "<<forced<<"\n";
        for (const auto& pair:counts) std::cout<<pair.first<<" "<<pair.second<<"\n";
        return 0;
    }
    return 7;
}
