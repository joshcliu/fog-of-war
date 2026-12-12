// Count one-turn risk on every recorded own move, before exposing any referee labels.
#include "belief.cpp"
#include <iostream>

bool endangered(const State& board,bool side) {
    U king=board.pieces[5]&board.colors[side];
    if(!king) throw std::runtime_error("king absent");
    return attacked(board,__builtin_ctzll(king),!side);
}

int main(int argc,char** argv) {
    try {
        if(argc!=3)return 2;
        bool side=std::string(argv[1])=="white";
        initialize();
        Pool pool(side,4000000);
        pool.overflow_sample=262144;
        pool.overflow_seed=std::stoull(argv[2]);
        bool empty=false;
        std::string line;
        while(std::getline(std::cin,line)) {
            if(line.size()==64) {
                if(!empty && fb_observe(&pool,line.c_str(),0.)) {
                    if(pool.error!="empty")throw std::runtime_error(pool.error);
                    empty=true;pool.states.clear();
                }
                continue;
            }
            if(line.rfind("move ",0)!=0)throw std::runtime_error("bad private frame");
            std::string name=line.substr(5);
            if(empty) {
                std::cout<<name<<" 0 "<<pool.overflow_updates<<" 0 0 0 -\n";
                continue;
            }
            Move played=parse_move(name);
            std::vector<std::pair<std::string,Move>> legal;
            moves(pool.states.front(),side,[&](Move m){legal.emplace_back(uci(m),m);});
            std::sort(legal.begin(),legal.end(),[](const auto& l,const auto& r){return l.first<r.first;});
            if(std::none_of(legal.begin(),legal.end(),[&](const auto& m){return m.first==name;}))
                throw std::runtime_error("recorded move absent");
            size_t pre=0,created=0,persisted=0;
            for(const auto& b:pool.states) {
                bool before=endangered(b,side),after=endangered(::apply(b,played),side);
                pre+=before;created+=after&&!before;persisted+=after&&before;
            }
            std::string witness="-";
            if(created+persisted) for(const auto& [text,m]:legal) {
                if(text==name)continue;
                if(std::none_of(pool.states.begin(),pool.states.end(),[&](const State& b){return endangered(::apply(b,m),side);})) {
                    witness=text;break;
                }
            }
            std::cout<<name<<' '<<pool.states.size()<<' '<<pool.overflow_updates<<' '<<pre<<' '<<created<<' '<<persisted<<' '<<witness<<'\n';
            if(fb_move(&pool,name.c_str()))throw std::runtime_error(pool.error);
        }
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
