#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <vector>

namespace mass_audit {
constexpr size_t missing=std::numeric_limits<size_t>::max();
struct Board {
    size_t index; double selected; size_t old;
    size_t carried=0, fresh=0; double stock=0, first_stock=0, first_corrected=0;
};
struct Member {size_t board; bool fresh; double stock;};
struct Effect {
    double selected=0, stock=0, first_stock=0, first_corrected=0;
    double tv_mass=0, tv_prior=0, max_prior=0;
    size_t partial=0, rebuilt=0, absent_old=0, multi=0, ignored=0;
};
inline bool close(double a,double b){return std::abs(a-b)<=1e-8*(1+std::max(std::abs(a),std::abs(b)));}
inline double total(const std::vector<double>& x){return std::accumulate(x.begin(),x.end(),0.);}
inline void scale(std::vector<double>& x){double s=total(x);if(s>0)for(auto& v:x)v/=s;}
inline Effect measure(std::vector<Board>& boards,const std::vector<std::vector<Member>>& groups,
                      const std::vector<double>& stock_priors,double weight){
    if(groups.size()!=stock_priors.size())throw std::runtime_error("mismatched group prior");
    Effect effect;
    for(const auto& g:groups){
        effect.multi+=g.size()>1;
        for(const auto& r:g){
            if(r.board==missing){
                if(r.fresh || r.stock!=0.)throw std::runtime_error("unselected board has weight");
                continue;
            }
            auto& b=boards.at(r.board);
            if(r.fresh)++b.fresh;else ++b.carried;
            const double expected=r.fresh?b.selected:b.selected/b.old;
            if(!std::isfinite(expected)||!close(r.stock,expected))
                throw std::runtime_error("carry copy has unexpected pre-cap weight");
            b.stock+=r.stock;
        }
    }
    for(const auto& b:boards){
        if((b.fresh && (b.carried || b.fresh!=1))|| (!b.fresh && !b.carried) || b.carried>b.old)
            throw std::runtime_error("missing selected state or invalid duplicates");
        effect.partial+=b.carried>0 && b.carried<b.old;
        effect.rebuilt+=b.old>0 && b.fresh;
        effect.absent_old+=b.old==0;
        effect.selected+=b.selected;effect.stock+=b.stock;
    }
    std::vector<double> orig(groups.size()),corrected(groups.size());
    for(size_t i=0;i<groups.size();++i){
        const auto& g=groups[i];
        for(size_t j=1;j<g.size();++j)effect.ignored+=g[j].stock>0.;
        if(g.empty()||g.front().board==missing)continue;
        const auto& first=g.front();
        auto& b=boards[first.board];
        orig[i]=first.stock;corrected[i]=b.selected/(b.carried+b.fresh);
        b.first_stock+=orig[i];b.first_corrected+=corrected[i];
    }
    effect.first_stock=total(orig);effect.first_corrected=total(corrected);
    scale(orig);scale(corrected);
    std::vector<double> old=stock_priors, next=stock_priors;
    for(size_t i=0;i<groups.size();++i){
        const double difference=corrected[i]-orig[i];effect.tv_mass+=.5*std::abs(difference);
        next[i]+=weight*difference;
        if(next[i]<-1e-9)throw std::runtime_error("negative counterfactual group prior");
    }
    scale(old);scale(next);
    for(size_t i=0;i<groups.size();++i){
        const double delta=std::abs(next[i]-old[i]);effect.tv_prior+=.5*delta;
        effect.max_prior=std::max(effect.max_prior,delta);
    }
    return effect;
}
}
