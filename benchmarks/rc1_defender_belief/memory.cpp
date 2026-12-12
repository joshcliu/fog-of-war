// Oracle-only: reveal a single historical board, then rebuild using defender evidence alone.
#include "belief.cpp"
#include <iostream>

bool threatened_king(const State& s){
    U k=s.colors[s.turn]&s.pieces[5];
    if(!k)throw std::runtime_error("missing king");
    return attacked(s,__builtin_ctzll(k),!s.turn);
}
void consume(Pool& pool,const std::string& op,const std::string& v){
    if(op!="o" && op!="m")throw std::runtime_error("bad operation");
    int error=op=="o"?fb_observe(&pool,v.c_str(),0.):fb_move(&pool,v.c_str());
    if(error)throw std::runtime_error(pool.error);
}
int main(int argc,char** argv){
    if(argc!=2)return 2;
    initialize();
    const bool side=std::string(argv[1])=="white";
    Pool full(side,4000000);
    std::string cmd,v;
    std::unordered_set<State,Hash> full_set;
    while(std::cin>>cmd){
        if(cmd=="o" || cmd=="m"){std::cin>>v;consume(full,cmd,v);continue;}
        if(cmd=="verify"){
            size_t threats,n;std::cin>>threats>>n;
            full_set={full.states.begin(),full.states.end()};
            if(n!=full_set.size() || threats!=size_t(std::count_if(full.states.begin(),full.states.end(),threatened_king)))
                throw std::runtime_error("teacher label mismatch");
            continue;
        }
        if(cmd!="suffix")throw std::runtime_error("invalid query");
        int depth,number;std::cin>>depth>>number;
        std::string fen;std::getline(std::cin>>std::ws,fen);
        Pool tmp(side,4000000);
        if(fb_reset(&tmp,fen.c_str()))throw std::runtime_error(tmp.error);
        for(int i=0;i<number;++i){std::cin>>cmd>>v;consume(tmp,cmd,v);}
        size_t threats=0;
        for(const auto& b:tmp.states){
            if(!full_set.count(b))throw std::runtime_error("endpoint missing from complete teacher filter");
            threats+=threatened_king(b);
        }
        std::cout<<depth<<' '<<threats<<' '<<tmp.states.size()<<'\n';
    }
}
