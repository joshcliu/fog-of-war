#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>
using namespace obscuro;
int main(){
    initialize();
    std::string color,line;
    std::getline(std::cin,color);
    bool white=color=="white";
    Pool standard(white,64),sliced(white,64);
    standard.overflow_sample=sliced.overflow_sample=32;
    standard.overflow_seed=sliced.overflow_seed=78901;
    ClockTracker tracker(sliced,16);
    // Force the production handoff on its first eligible child, at mid-parent.
    sliced.clock_owner=&tracker;
    sliced.clock_take=[](void* ctx,Pool& p,const char* v,ClockLayer::Boards& seen,size_t i,size_t j){
        static_cast<ClockTracker*>(ctx)->adopt(p,v,seen,i,j);
        p.clock_take=nullptr;throw std::runtime_error("clock handoff");
    };
    bool active=false;int compared=0;unsigned clock_yields=0;
    while(std::getline(std::cin,line)){
        bool act=line.rfind("move ",0)==0;
        std::string text=act?line.substr(5):line;
        auto sync=[&](Pool& pool){if(act)move_pool(pool,text);else observe_pool(pool,text);};
        try{sync(standard);}catch(const std::exception& e){
            if(std::string(e.what())!="Native belief: empty")throw;
            if(!active)return 2;
            tracker.append(act,text);
            try{tracker.advance(sliced,infinity);}catch(const std::exception& err){
                if(std::string(err.what())=="Native belief: empty")break;throw;
            }
            return 3;
        }
        if(!active){
            try{sync(sliced);}catch(const std::exception& e){
                if(std::string(e.what())!="Native belief: clock handoff")throw;
                active=true;
            }
        }else tracker.append(act,text);
        if(active){
            while(!tracker.queue.empty()){
                auto before=tracker.work;tracker.advance(sliced,infinity,3);
                if(tracker.work<=before)return 4;
                clock_yields++;
            }
        }
        if(sliced.states!=standard.states||sliced.started!=standard.started||sliced.pending!=standard.pending||
           sliced.overflow_updates!=standard.overflow_updates)return 5;
        if(active)++compared;
    }
    if(!active||clock_yields<3||compared<2)return 6;
    std::cout<<"verified "<<compared<<" operation endpoints across "<<clock_yields<<" bounded slices\n";
}
