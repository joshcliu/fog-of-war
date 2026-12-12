#include "belief.cpp"
#include <iostream>
#include <map>
#include <numeric>
#include <random>

int material(const State& s,bool side) {
    constexpr int value[]{1,3,3,5,9};
    int result=0;
    for(int k=0;k<5;++k)
        result+=value[k]*(__builtin_popcountll(s.pieces[k]&s.colors[side])-
                          __builtin_popcountll(s.pieces[k]&s.colors[!side]));
    return result;
}
int captured_square(const State& s,Move m) {
    if(s.occupied()&bit(m.to))return m.to;
    if(s.kind(m.from)==0 && m.to==s.ep && (m.from%8!=m.to%8))
        return m.to+(s.turn?-8:8);
    return -1;
}

int main(int argc,char** argv) {
    if(argc!=2)return 2;
    initialize(); bool side=std::string(argv[1])=="white";
    Pool pool(side,1000000);
    std::string kind,text;
    while(std::cin>>kind>>text){
        if(kind=="VIEW" || kind=="OWN"){
            int failed=kind=="VIEW"?fb_observe(&pool,text.c_str(),5.):fb_move(&pool,text.c_str());
            if(failed){std::cout<<"STOP "<<pool.error<<"\n";return 0;}
            continue;
        }
        if(kind!="GRADE" || pool.states.empty() || pool.pending || !pool.started)return 3;
        Move candidate=parse_move(text);
        std::vector<size_t> ix(pool.states.size());
        std::iota(ix.begin(),ix.end(),0);
        std::mt19937_64 rng(80822527);
        if(ix.size()>4096){std::shuffle(ix.begin(),ix.end(),rng);ix.resize(4096);}
        size_t immediate=0,any=0,any_loss=0;
        std::map<std::string,std::pair<size_t,size_t>> responses;
        for(auto idx:ix){
            const State& parent=pool.states[idx];
            if(parent.turn!=side) return 4;
            bool legal=false;
            moves(parent,side,[&](Move m){legal|=m.from==candidate.from&&m.to==candidate.to&&m.promotion==candidate.promotion;});
            if(!legal)return 5;
            const auto next=apply(parent,candidate);
            if(!survived(next,side)){++immediate;continue;}
            const auto start=material(parent,side);
            bool seen=false,loss=false;
            moves(next,!side,[&](Move m){
                if(captured_square(next,m)!=candidate.to) return;
                const auto reply=apply(next,m);
                if(!survived(reply,!side))return;
                int best=material(reply,side);
                moves(reply,side,[&](Move own){
                    if(captured_square(reply,own)!=m.to)return;
                    auto recapture=apply(reply,own);
                    if(survived(recapture,side))best=std::max(best,material(recapture,side));
                });
                auto& r=responses[uci(m)];
                ++r.first;seen=true;
                if(best<=start-3){++r.second;loss=true;}
            });
            any+=seen;any_loss+=loss;
        }
        std::cout<<"OK "<<pool.states.size()<<' '<<ix.size()<<' '<<immediate<<' '<<any<<' '<<any_loss<<'\n';
        for(auto& [move,r]:responses)std::cout<<move<<' '<<r.first<<' '<<r.second<<'\n';
        return 0;
    }
    return 6;
}
