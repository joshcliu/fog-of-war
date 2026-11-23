#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <vector>

namespace tactical32 {
struct Catalog {
    std::vector<int> kings;
    std::vector<std::vector<int>> edges;
    std::vector<int> action;
    std::vector<double> weight;
};

// Starting from the ordinary sample preserves common randomness and all existing
// witnessed replies. A witness is a complete (own move, king-capturing reply).
inline int improve(const Catalog& cat, std::vector<int>& selected) {
    if (selected.empty() || selected.size()==cat.weight.size() || cat.action.empty()) return 0;
    const int actions=*std::max_element(cat.action.begin(),cat.action.end())+1;
    std::vector<double> p_edge(cat.action.size()),p_action(actions);
    std::vector<int> stamp(actions,-1),times(cat.action.size()),royal(64);
    std::vector<bool> used(cat.weight.size()),original(actions),covered(actions);
    for(size_t i=0;i<cat.edges.size();++i){
        for(int e:cat.edges[i]){
            const int a=cat.action[e];
            p_edge[e]+=cat.weight[i];
            if(stamp[a]!=int(i)){p_action[a]+=cat.weight[i];stamp[a]=int(i);}
        }
    }
    for(int i:selected){
        used[i]=true; ++royal[cat.kings[i]];
        for(int e:cat.edges[i]){++times[e];original[cat.action[e]]=true;}
    }
    covered=original;
    int swaps=0;
    for(;swaps<4;++swaps){
        int best=-1,donor=-1;
        double best_gain=0.;
        // Only remove a board whose exact replies are all still represented.
        std::vector<int> disposable;
        for(size_t slot=0;slot<selected.size();++slot){
            int i=selected[slot];
            if(std::none_of(cat.edges[i].begin(),cat.edges[i].end(),[&](int e){return times[e]==1;}))
                disposable.push_back(int(slot));
        }
        if(disposable.empty())break;
        std::stable_sort(disposable.begin(),disposable.end(),[&](int x,int y){
            return cat.weight[selected[x]]<cat.weight[selected[y]];
        });
        int added=-1;
        for(int a=0;a<actions;++a)if(covered[a]&&!original[a])added=a;
        for(size_t i=0;i<cat.edges.size();++i){
            if(used[i])continue;
            int novel=-1;
            bool allowed=true;
            double gain=0.;
            for(int e:cat.edges[i]){
                int a=cat.action[e];
                if(!covered[a]){
                    if(added>=0 || (novel>=0 && novel!=a) || p_action[a]<.05){allowed=false;break;}
                    novel=a;
                }
                if(!times[e])gain+=p_edge[e];
            }
            if(!allowed)continue;
            if(novel>=0)gain-=.03;
            if(gain<=0 || gain<best_gain || (gain==best_gain && best>=0 && cat.weight[i]<=cat.weight[best]))continue;
            for(int slot:disposable){
                int old=selected[slot];
                if(royal[cat.kings[old]]==1 && cat.kings[i]!=cat.kings[old])continue;
                best=int(i);donor=slot;best_gain=gain;break;
            }
        }
        if(best<0)break;
        int old=selected[donor];
        used[old]=false;used[best]=true;
        --royal[cat.kings[old]]; ++royal[cat.kings[best]];
        for(int e:cat.edges[old])--times[e];
        for(int e:cat.edges[best]){++times[e];covered[cat.action[e]]=true;}
        selected[donor]=best;
    }
    return swaps;
}
}
