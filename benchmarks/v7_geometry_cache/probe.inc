U mix_hash(U h,U a){return h^(a+0x9e3779b97f4a7c15ULL+(h<<6)+(h>>2));}
int main(int argc,char** argv){
    if(argc!=3)return 1;
    initialize();Pool p(std::string(argv[1])=="white",4000000);
    p.overflow_seed=std::stoull(argv[2]);p.overflow_sample=p.spare_limit=262144;
    double total=0.,last=0.;
    for(std::string line;std::getline(std::cin,line);){
        auto start=Clock::now();
        int rc=line.rfind("move ",0)==0?fb_move(&p,line.c_str()+5):fb_observe(&p,line.c_str(),0.);
        last=seconds_since(start);total+=last;
        if(rc)throw std::runtime_error(p.error);
        U h=0;
        for(const State& s:p.states)h=mix_hash(h,Hash{}(s));
        for(const State& s:p.spare_boards)h=mix_hash(h,Hash{}(s));
        std::cout<<p.states.size()<<" "<<p.spare_boards.size()<<" "<<p.generated<<" "<<h<<"\n";
    }
    std::cerr<<std::setprecision(12)<<total<<" "<<last<<" "<<peak_rss();
}
