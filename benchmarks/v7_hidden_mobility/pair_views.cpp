#include "belief.cpp"
#include <iostream>
int main(int argc,char** argv){
    if(argc!=6)return 1;
    initialize();
    const bool mover=std::string(argv[1])=="mover";
    Pool p(std::string(argv[2])=="white",4000000);
    p.overflow_sample=p.spare_limit=262144;
    std::string line;
    while(std::getline(std::cin,line) && line!="fork"){
        int fail=line.rfind("move ",0)==0?fb_move(&p,line.c_str()+5):fb_observe(&p,line.c_str(),0.);
        if(fail) throw std::runtime_error(p.error);
        if(p.overflow_updates || p.states.size()>2000000){
            std::cout<<"censored\n";return 0;
        }
    }
    std::cout<<p.states.size();
    for(int i=0;i<2;++i){
        std::string view;
        if(!std::getline(std::cin,view) || view.size()!=64)return 2;
        auto other=p;
        if(mover && fb_move(&other,argv[3+i]))throw std::runtime_error(other.error);
        if(fb_observe(&other,view.c_str(),0.))throw std::runtime_error(other.error);
        std::cout<<" "<<(other.overflow_updates?-1LL:static_cast<long long>(other.states.size()));
    }
    std::cout<<"\n";
}
