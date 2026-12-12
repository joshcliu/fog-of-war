#pragma once
#include <unordered_map>
#include <cstddef>

// The cap applies to histories. A partially surviving board should carry its
// selected weight exactly once across the histories that still represent it.
template<class Groups,class Selected,class History>
void conserve_weighted_histories(Groups& groups,const Selected& selected,History actual,bool me){
    using Key=typename Selected::key_type;
    std::unordered_map<Key,std::size_t,typename Selected::hasher> survivors;
    for(const auto& group:groups)for(const auto& root:group.roots){
        if(root.mass>0. && !root.by_weight && root.node->histories[me]==actual)
            ++survivors[root.node->board];
    }
    for(auto& group:groups)for(auto& root:group.roots){
        if(root.mass>0. && !root.by_weight && root.node->histories[me]==actual){
            const auto& state=root.node->board;
            root.mass=selected.at(state).first/double(survivors.at(state));
        }
    }
}
