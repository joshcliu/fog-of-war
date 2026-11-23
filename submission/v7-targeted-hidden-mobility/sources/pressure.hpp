#pragma once
#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <deque>
#include <string>
#include <vector>
#include "frozen_weights.hpp"

class PressureForecast {
    struct Change { int differences, own_lost; };
    std::deque<Change> history;
    bool white;
    bool ours(char c) const { return white ? std::isupper(c) : std::islower(c); }
    bool enemy(char c) const { return white ? std::islower(c) : std::isupper(c); }

    bool sees(const std::string& board, int src, int dst) const {
        int dx=dst%8-src%8, dy=dst/8-src/8;
        int x=std::abs(dx), y=std::abs(dy);
        switch (std::tolower(board[src])) {
            case 'p': return x==1 && dy==(white?-1:1);
            case 'n': return x*y==2;
            case 'k': return std::max(x,y)==1;
            case 'b': if(x!=y) return false; break;
            case 'r': if(dx && dy) return false; break;
            case 'q': if(dx && dy && x!=y) return false; break;
            default: return false;
        }
        const int step=(dx>0)-(dx<0)+8*((dy>0)-(dy<0));
        for(int s=src+step;s!=dst;s+=step) if(board[s]!='-') return false;
        return true;
    }
public:
    explicit PressureForecast(bool white_side):white(white_side) {}
    void observe(const std::vector<std::string>& views) {
        if(views.size()!=2) return;
        Change change{};
        for(int s=0;s<64;++s){
            change.differences+=views[0][s]!=views[1][s];
            change.own_lost+=int(ours(views[0][s]))-int(ours(views[1][s]));
        }
        history.push_front(change);
        if(history.size()>10) history.pop_back();
    }
    double probability(const std::string& view, int turn, size_t positions) const {
        std::array<double,16> f{};
        f[0]=turn/20.; f[1]=std::min(turn,20)/20.; f[2]=std::min(turn,40)/40.;
        f[3]=std::log1p(double(positions)); f[4]=positions==0;
        std::array<bool,64> seen{};
        for(int src=0;src<64;++src){
            const char c=view[src];
            f[5]+=c=='?'; f[8]+=ours(c);
            if(!enemy(c)) continue;
            ++f[6]; f[7]+=std::tolower(c)=='p'; f[11]+=std::tolower(c)=='k';
            for(int dst=0;dst<64;++dst)
                if(ours(view[dst]) && sees(view,src,dst)) seen[dst]=true;
        }
        for(int dst=0;dst<64;++dst) if(seen[dst]){
            ++f[9];
            const int k=std::tolower(view[dst]);
            f[10]+=k=='r'||k=='q';
        }
        for(int s:{27,28,35,36}) f[12]+=view[s]=='?';
        const size_t short_n=std::min<size_t>(5,history.size());
        for(size_t j=0;j<history.size();++j){
            if(j<short_n){
                f[13]+=(history[j].differences==0)/double(short_n);
                f[14]+=history[j].differences/double(short_n);
            }
            f[15]+=history[j].own_lost/double(history.size());
        }
        double logit=pressure_weights[0];
        for(size_t j=0;j<f.size();++j)
            logit+=pressure_weights[j+1]*(f[j]-pressure_means[j])/pressure_scales[j];
        return 1./(1.+std::exp(-std::clamp(logit,-35.,35.)));
    }
};
