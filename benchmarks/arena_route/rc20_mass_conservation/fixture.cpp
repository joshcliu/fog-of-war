#include <array>
#include <vector>
#include <utility>
#include <cmath>
#include <iostream>
#include "conserve.hpp"
struct Node {int board;std::array<int,2> histories;};
struct Root {const Node* node;double mass;bool by_weight;};
struct Group {std::vector<Root> roots;};
int main(){
    Node a{11,{7,3}},b{22,{7,7}},c{33,{7,9}},off{11,{5,3}},zero{44,{7,10}};
    std::vector<Group> g{{{{&a,3,false},{&off,0,false},{&zero,0,false}}},
                          {{{&b,8,true}}},{{{&c,2,false}}},{{{&c,2,false}}}};
    std::unordered_map<int,std::pair<double,size_t>> sample{{11,{12,0}},{22,{8,1}},{33,{4,2}}};
    conserve_weighted_histories(g,sample,7,false);
    if(g[0].roots[0].mass!=12||g[0].roots[1].mass||g[0].roots[2].mass||
       g[1].roots[0].mass!=8||g[2].roots[0].mass!=2||g[3].roots[0].mass!=2)return 1;
    std::cout<<"production positive survivor, fresh, full-survival, zero and off-path fixture passed\n";
}
