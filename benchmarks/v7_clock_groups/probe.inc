int main(int argc,char** argv){
    if(argc!=5)return 1;
    initialize();Pool p(std::string(argv[1])=="white",std::stoull(argv[3]));
    p.overflow_seed=std::stoull(argv[2]);p.overflow_sample=p.spare_limit=262144;
    double elapsed=0;
    for(std::string line;std::getline(std::cin,line);){
        auto start=Clock::now();
        int rc=line.rfind("move ",0)==0?fb_move(&p,line.c_str()+5):fb_observe(&p,line.c_str(),0.);
        if(rc)throw std::runtime_error(p.error);
        elapsed=seconds_since(start);
    }
    auto rss=peak_rss();
    const size_t active=p.states.size(),spare=p.spare_boards.size();
    if(!p.overflow_updates){
        auto key=[](const State& s){return std::tie(s.pieces,s.colors,s.promoted,s.rights,s.halfmove,s.fullmove,s.ep,s.turn);};
        std::sort(p.states.begin(),p.states.end(),[&](const State& a,const State& b){return key(a)<key(b);});
    }
    std::ofstream out(argv[4],std::ios::binary);
    for(const State& s:p.states)write_board(out,s);
    for(const State& s:p.spare_boards)write_board(out,s);
    out.close();if(!out)return 3;
    std::cout<<"{\"seconds\":"<<std::setprecision(10)<<elapsed<<",\"rss\":"<<rss<<",\"active\":"<<active
             <<",\"spare\":"<<spare<<",\"sampled\":"<<p.overflow_updates<<",\"children\":"<<p.generated<<"}\n";
}
