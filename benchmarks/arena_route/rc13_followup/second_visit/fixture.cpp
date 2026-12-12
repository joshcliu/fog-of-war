#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
using TrailPtr=std::shared_ptr<const Trail>;

static void demand(bool yes){if(!yes)throw std::runtime_error("second visit fixture failed");}
static TrailPtr add(TrailPtr parent,State board){
    return std::make_shared<Trail>(Trail{board,parent,parent?parent->depth+1:0});
}
static TrailPtr cycle(TrailPtr root,const std::vector<std::string>& moves){
    for(const auto& move:moves)root=add(root,::apply(root->position,parse_move(move)));
    return root;
}
int main(){
    initialize();
    const std::string board="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR ";
    for(bool white:{true,false}){
        auto root=add({},from_fen(board+(white?"w":"b")+" KQkq - 0 1"));
        std::vector<std::string> moves=white?std::vector<std::string>{"g1f3","g8f6","f3g1","f6g8"}:
                                             std::vector<std::string>{"g8f6","g1f3","f6g8","f3g1"};
        auto two=cycle(root,moves);
        demand(!four_ply_return(root)&&four_ply_return(two)&&!repeated(two));
        demand(second_visit_value(two,.8,.25)==.8*(1.-.25));
        demand(second_visit_value(two,-.8,.25)==-.8*(1.-.25));
        demand(second_visit_value(two,.8,0.)==.8);
        auto changed=two->position;changed.rights=0;
        demand(!four_ply_return(add(two->previous,changed)));
        changed=two->position;changed.ep=white?40:16;
        demand(four_ply_return(add(two->previous,changed))); // no pawn can take en passant
        auto three=cycle(two,moves);
        Recall history;std::vector<std::unique_ptr<Evaluator>> engines;RNG rng(17);
        Search search(white,history,engines,rng);
        auto node=search.leaf(three->position,{},three->previous);
        demand(node->terminal&&node->value==0.);
    }
    auto pawn=add({},from_fen("4k3/8/8/Pp6/8/8/8/4K3 w - b6 8 1"));
    auto p=pawn;for(int i=0;i<3;++i)p=add(p,pawn->position);
    auto changed=pawn->position;changed.ep=-1;
    demand(!four_ply_return(add(p,changed))); // a legal en passant changes the repetition key
    std::cout<<"both colors, values, terminal precedence, rights and EP passed\n";
}
