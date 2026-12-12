#include <cassert>
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){
    auto root=std::make_shared<Node>();
    for(int i=0;i<5;i++)root->children.push_back(std::make_shared<Node>());
    root->info=std::make_shared<Info>(Identity{true,0},std::vector<Move>(5));
    auto& i=*root->info;
    i.utilities={.6,.54,.4,.59,.58};i.rm.strategy={1.,0.,0.,0.,0.};i.rm.updates=1;
    assert(!sibling_leaf(root,0));root->fresh=false;
    root->children[3]->terminal=true;root->children[4]->expanding=true;
    assert(sibling_leaf(root,0)==root->children[1]);
    root->children[1]->children.push_back(std::make_shared<Node>());
    assert(!sibling_leaf(root,0));i.rm.strategy[2]=.01;
    assert(sibling_leaf(root,0)==root->children[2]);
    i.rm.updates=0;assert(!sibling_leaf(root,0));assert(!sibling_leaf({},0));
}
