#include "belief.cpp"
#include "runtime.hpp"
#include <iostream>
#include <iomanip>
#include <map>

// A diagnostic of the qualified leaf on every compatible board. It does not
// execute CFR or substitute uniform board counts for the live gadget weights.
int main(int argc, char** argv) {
    if(argc!=2) return 1;
    initialize();
    bool side=std::string(argv[1])=="white";
    Pool pool(side,100000);
    std::string op,arg;
    while(std::cin>>op>>arg){
        if(op=="OWN" || op=="VIEW"){
            if(op=="OWN"?fb_move(&pool,arg.c_str()):fb_observe(&pool,arg.c_str(),8.))
                throw std::runtime_error(pool.error);
            continue;
        }
        if(op!="GRADE" || pool.pending || pool.states.empty()) return 2;
        struct Counts{size_t worlds=0,immediateLoss=0; double forecastLoss=0.,forecastWin=0.;};
        std::map<std::string,Counts> report;
        for(const auto& s:pool.states){
            if(s.turn!=side)return 3;
            king_horizon::Position before(s);
            moves(s,side,[&](Move m){
                auto& c=report[uci(m)];
                c.worlds++;
                auto child=apply(s,m);
                auto outcome=obscuro::terminal(child);
                if(outcome){
                    double mine=*outcome*(side?1:-1);
                    c.immediateLoss+=mine<0;c.forecastLoss+=mine<0;c.forecastWin+=mine>0;
                }else{
                    king_horizon::Position after(child);
                    auto p=king_horizon::forecast(king_horizon::features(s,before,child,after,true),
                                                  king_horizon::features(s,before,child,after,false));
                    c.forecastLoss+=p[side?2:1];c.forecastWin+=p[side?1:2];
                }
            });
        }
        std::cout<<std::setprecision(17);
        for(auto& [move,c]:report){
            if(c.worlds!=pool.states.size()) return 4;
            std::cout<<move<<' '<<c.worlds<<' '<<c.immediateLoss<<' '<<c.forecastLoss/c.worlds<<' '<<c.forecastWin/c.worlds<<'\n';
        }
        return report.count(arg)?0:5;
    }
    return 6;
}

