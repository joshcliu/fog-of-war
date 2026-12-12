#include "belief.cpp"
#include "runtime.hpp"
#include <iomanip>
#include <iostream>

// Read just one seat's views, previous actions and the move to evaluate.
int main(int argc,char** argv){
    if(argc!=11) return 2;
    initialize();
    bool white=std::string(argv[1])=="white";
    uint64_t seed=std::stoull(argv[2]);
    std::array<double,8> coarse;
    for(size_t i=0;i<coarse.size();i++)coarse[i]=std::stod(argv[3+i]);
    Pool pool(white,4096);
    pool.overflow_sample=512;pool.overflow_seed=seed;
    obscuro::RNG rng(seed^2200737777ULL);
    std::string command,argument;
    std::cout<<std::setprecision(17);
    while(std::cin>>command>>argument){
        if(command=="VIEW" || command=="OWN"){
            if(command=="OWN"?fb_move(&pool,argument.c_str()):fb_observe(&pool,argument.c_str(),0.)){
                std::cout<<"STOP "<<pool.error<<'\n';
                return pool.error=="empty"?0:3;
            }
            continue;
        }
        if(command!="FORECAST" || pool.states.empty() || pool.pending || !pool.started)return 4;
        Move action=parse_move(argument);
        auto indices=obscuro::sample_indices(pool.states.size(),128,rng);
        std::array<std::array<double,4>,2> sums{};
        for(size_t i=0;i<indices.size();i++){
            auto& board=pool.states[indices[i]];
            bool legal=false;
            moves(board,white,[&](Move m){legal|=m.from==action.from && m.to==action.to && m.promotion==action.promotion;});
            if(board.turn!=white || !legal) return 5;
            auto child=apply(board,action);
            auto terminal=obscuro::terminal(child);
            if(terminal){
                size_t index=*terminal>0?1:*terminal<0?2:3;
                sums[0][index]++;sums[1][index]++;
            }else{
                king_horizon::Position previous(board),current(child);
                auto w=king_horizon::features(board,previous,child,current,true);
                auto b=king_horizon::features(board,previous,child,current,false);
                auto p=king_horizon::forecast(w,b);
                std::array<double,4> simple{0.,std::inner_product(w.begin(),w.begin()+5,coarse.begin(),0.),
                    std::inner_product(b.begin(),b.begin()+5,coarse.begin(),0.),coarse[5]+coarse[6]*w[3]+coarse[7]*w[4]};
                double largest=*std::max_element(simple.begin(),simple.end()), total=0;
                for(auto& x:simple){x=std::exp(x-largest);total+=x;}
                for(size_t k=0;k<4;k++){sums[0][k]+=simple[k]/total;sums[1][k]+=p[k];}
            }
            for(size_t width:{1,8,32,128})if(i+1==std::min(width,indices.size())){
                std::cout<<width<<' '<<i+1<<' '<<pool.states.size()<<' '<<pool.overflow_updates;
                for(const auto& model:sums)for(double v:model)std::cout<<' '<<v/(i+1);
                std::cout<<'\n';
            }
        }
    }
}

