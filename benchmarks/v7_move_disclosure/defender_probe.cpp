// Calibration readout receives only the defender's private prefix and a candidate new view.
#include "belief.cpp"
#include "runtime.hpp"
using namespace obscuro;

int main(int argc,char** argv){
 try{
    if(argc!=3 && argc!=4) return 2;
    const bool hideView=argc==4 && std::string(argv[3])=="blind";
    initialize();
    bool side=std::string(argv[1])=="white";Pool p(side,4000000);
    std::string line;
    while(std::getline(std::cin,line)&&line!="fork"){
        int rc=line.rfind("move ",0)==0 ? fb_move(&p,line.c_str()+5):fb_observe(&p,line.c_str(),0.);
        if(rc)throw std::runtime_error(p.error);
    }
    if(p.pending||!p.started||!std::getline(std::cin,line))throw std::runtime_error("incomplete private prefix");
    auto check=p;
    if(fb_observe(&check,line.c_str(),0.))throw std::runtime_error(check.error);
    std::unordered_set<State,Hash> seen;
    Evidence view(line,side);
    std::set<std::string> targetMenu;
    for(auto b:actions(check.states.front()))targetMenu.insert(uci(b));
    std::map<std::string,std::map<std::string,double>> value;
    std::map<std::string,double> masses;
    Evaluator eval(argv[2]);
    for(const auto& parent:p.states){
        auto alternatives=actions(parent);
        double mass=1./(p.states.size()*alternatives.size());
        for(auto a:alternatives){
            auto s=::apply(parent,a);
            if(s.halfmove>=100 || !survived(s,!side))continue;
            if(hideView){
                std::set<std::string> menu;
                for(auto b:actions(s))menu.insert(uci(b));
                if(menu!=targetMenu)continue;
            }else if(!view.matches(s))continue;
            seen.insert(s);
            const auto replies=actions(s);std::vector<State> children;
            for(auto b:replies)children.push_back(::apply(s,b));
            auto scores=eval.children(s,replies,children);
            auto name=uci(a);
            if(masses[name]>0 && value[name].size()!=replies.size())throw std::runtime_error("menu size differs");
            masses[name]+=mass;
            for(size_t k=0;k<replies.size();++k)
                value[name][uci(replies[k])]+=mass*(1.+(side?1.:-1.)*scores[k])*.5;
        }
    }
    if(!hideView && seen.size()!=check.states.size())throw std::runtime_error("defender belief differs");
    for(auto& s:check.states)if(!seen.count(s))throw std::runtime_error("missing compatible board");
    std::cout<<p.states.size()<<' '<<seen.size()<<'\n'<<std::setprecision(17);
    for(auto& [a,vals]:value){
        std::cout<<a<<' '<<masses.at(a);
        for(auto& [b,v]:vals) std::cout<<' '<<b<<' '<<v/masses.at(a);
        std::cout<<'\n';
    }
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
