#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;

static void demand(bool yes,const std::string& message){
    if(!yes)throw std::runtime_error(message);
}

static void test_case(const std::string& engine,const std::string& fen,const std::string& castle,
                      bool enabled,bool expect_score,double value){
    State parent=from_fen(fen);
    auto all=actions(parent);
    auto it=std::find_if(all.begin(),all.end(),[&](Move move){return uci(move)==castle;});
    demand(it!=all.end(),"No legal fog castle");
    std::vector<Move> moves={*it};
    std::vector<State> child={::apply(parent,*it)};
    demand(!terminal(parent)&&!terminal(child[0]),"Invalid case: Fog game already over");
    setenv("FOW_CASTLE_NO_PV",enabled?"1":"0",1);
    Evaluator eval(engine);
    Vec values;
    try{
        values=eval.children(parent,moves,child,now()+15.);
    }catch(const std::runtime_error& e){
        if(!expect_score&&std::string(e.what())=="Empty castling evaluation")return;
        throw;
    }
    demand(expect_score,"Accepted an unqualified no-PV reply");
    demand(values.size()==1&&std::abs(values[0]-value)<.001,"Wrong perspective or leaf value");
    demand(eval.castle_terminal_leaves==1&&eval.castle_fallbacks==1,"Repair counter mismatch");
    auto calls=eval.calls;
    demand(eval.children(parent,moves,child,now()+15.)==values&&eval.calls==calls,"Cache mismatch");
    demand(!terminal(child[0]),"Leaf value changed the game's terminal state");
}

int main(int argc,char** argv){
    if(argc!=3)return 2;
    const std::array<std::string,4> fen={
        "5k2/8/7N/b3Q3/8/8/8/4K2R w K - 0 1",
        "4k2r/8/8/8/B3q3/7n/8/5K2 b k - 0 1",
        "7k/5Q2/6P1/8/7P/8/3p4/3NK2R w K - 0 1",
        "3nk2r/3P4/8/7p/8/6p1/5q2/7K b k - 0 1"};
    try{
        initialize();
        for(size_t i=0;i<fen.size();++i){
            const std::string castle=(i%2)?"e8g8":"e1g1";
            test_case(argv[1],fen[i],castle,false,false,0.);
            test_case(argv[1],fen[i],castle,true,true,i>=2?0.:(i==0?1.:-1.));
        }
        for(std::string mode:{"no_score","ordinary_move","explicit_zero"}){
            setenv("CASTLE_FIXTURE_REPLY",mode.c_str(),1);
            test_case(argv[2],fen[0],"e1g1",true,mode=="explicit_zero",0.);
        }
        std::cout<<"4 old failures, 4 repaired mate/draw leaves, 3 parser controls passed\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
