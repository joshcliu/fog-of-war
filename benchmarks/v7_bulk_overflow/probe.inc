int main(int argc,char** argv){
    if(argc!=4)return 1;
    initialize();
    Pool p(std::string(argv[1])=="white",4000000);
    p.overflow_seed=std::stoull(argv[2]); p.spare_limit=262144; p.overflow_sample=262144;
    int updates=0;
    for(std::string line; std::getline(std::cin,line);){
        if(line.rfind("move ",0)==0){
            if(fb_move(&p,line.c_str()+5))throw std::runtime_error(p.error);
            continue;
        }
        if(line.size()!=64) return 2;
        auto start=Clock::now();
        if(fb_observe(&p,line.c_str(),0.))throw std::runtime_error(p.error);
        double elapsed=seconds_since(start);
        ++updates;
        if(p.overflow_updates){
            auto rss=peak_rss();
            std::ofstream out(argv[3],std::ios::binary);
            for(const auto& board:p.states)write_board(out,board);
            for(const auto& board:p.spare_boards)write_board(out,board);
            out.close();
            if(!out) return 3;
            std::cout<<"{\"seconds\":"<<std::setprecision(10)<<elapsed<<",\"rss\":"<<rss
                     <<",\"children\":"<<p.generated<<",\"active\":"<<p.states.size()
                     <<",\"reserve\":"<<p.spare_boards.size()<<",\"updates\":"<<updates<<"}\n";
            return 0;
        }
    }
    return 4;
}
