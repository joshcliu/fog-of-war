// The predict and label invocations receive separate players' transcripts.
#include "belief.cpp"
#include <iostream>
#include <numeric>
#include <random>

bool in_danger(const State& b) {
    const U king=b.pieces[5]&b.colors[b.turn];
    if(!king)throw std::runtime_error("missing defender king");
    return attacked(b,__builtin_ctzll(king),!b.turn);
}

bool continues(const State& b) {
    if(b.halfmove>=100 || !survived(b,!b.turn))return false;
    bool legal=false;
    moves(b,b.turn,[&](Move){legal=true;});
    return legal;
}

int main(int argc,char** argv){
    if(argc!=3)return 2;
    initialize();
    const bool predict=std::string(argv[1])=="predict";
    Pool pool(std::string(argv[2])=="white",4000000);
    std::string cmd;
    std::cout.precision(15);
    while(std::cin>>cmd){
        std::string text;
        if(cmd=="obs"){
            std::cin>>text;if(fb_observe(&pool,text.c_str(),0.))throw std::runtime_error(pool.error);
        }else if(cmd=="move"){
            std::cin>>text;if(fb_move(&pool,text.c_str()))throw std::runtime_error(pool.error);
        }else if(cmd=="count"){
            size_t n;std::cin>>n;if(n!=pool.states.size())throw std::runtime_error("private trace count mismatch");
        }else if(cmd=="label" && !predict){
            int ply;std::cin>>ply;
            size_t bad=0;
            for(const auto& b:pool.states)bad+=in_danger(b);
            std::cout<<ply<<' '<<bad<<' '<<pool.states.size()<<'\n';
        }else if(cmd=="predict" && predict){
            int ply;size_t cap;uint64_t seed;std::cin>>ply>>seed>>cap>>text;
            std::vector<size_t> order(pool.states.size());std::iota(order.begin(),order.end(),0);
            std::mt19937_64 rng(seed);std::shuffle(order.begin(),order.end(),rng);
            double hidden=0,announced=0,unchanged=0;size_t n=0;
            for(size_t k=0;k<std::min(order.size(),cap);++k){
                const auto& b=pool.states[order[k]];auto chosen=apply(b,parse_move(text));
                if(!continues(chosen))continue;
                const auto target=observation(chosen,chosen.turn);
                size_t legal=0,threats=0;
                moves(b,b.turn,[&](Move m){
                    const auto alternate=apply(b,m);
                    if(continues(alternate) && observation(alternate,alternate.turn)==target){
                        ++legal;threats+=in_danger(alternate);
                    }
                });
                if(!legal)throw std::runtime_error("chosen action absent from private view group");
                hidden+=double(threats)/legal;announced+=in_danger(chosen);
                unchanged+=observation(b,!b.turn)==target;++n;
            }
            std::cout<<ply<<' '<<n<<' '<<(n?announced/n:0)<<' '<<(n?unchanged/n:0)<<' '<<(n?hidden/n:0)<<'\n';
        }else throw std::runtime_error("invalid role command");
    }
}
