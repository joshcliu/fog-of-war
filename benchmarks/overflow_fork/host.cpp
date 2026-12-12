// Linux experiment host. Each Agent receives only its own private wire transcript.
#include "belief.cpp"
#include "adaptive.hpp"
#include <fcntl.h>
#include <sys/socket.h>
#include <dirent.h>

using namespace obscuro;
namespace {
int wire, spare, turn;
size_t baseline;
bool branched=false, fingerprint_pending=false;
std::string retained_digest;
std::unique_ptr<Agent> seats[2];

void send_line(const std::string& s) {
    std::string line=s+"\n";
    size_t done=0;
    while(done<line.size()){
        ssize_t n=send(wire,line.data()+done,line.size()-done,MSG_NOSIGNAL);
        if(n<=0) std::_Exit(70);
        done+=size_t(n);
    }
}
std::string read_line(){
    std::string line; char c;
    while(recv(wire,&c,1,0)==1){if(c=='\n')return line;line.push_back(c);}
    std::_Exit(0);
}
void sample_committed(Pool& pool,const std::vector<State>& boards){
    if(!fingerprint_pending||&pool!=&seats[turn]->belief)return;
    if(boards.size()<baseline)std::_Exit(71);
    uint64_t h=0xcbf29ce484222325ULL;
    for(size_t i=0;i<baseline;i++)h=(h^Hash{}(boards[i]))*1099511628211ULL;
    retained_digest=std::to_string(h);fingerprint_pending=false;
}
void boundary(Pool& pool,CompatibleSample& sample,size_t distinct){
    if(branched)return;
    const double pause_start=now();
    if(&pool!=&seats[turn]->belief||distinct!=pool.capacity+1||pool.overflow_updates||sample.kept.size())
        std::_Exit(71);
    send_line("HIT "+std::to_string(distinct));
    try {
        // No expansion workers survive Search::solve. Check before forking libc++ state.
        DIR* tasks=opendir("/proc/self/task"); if(!tasks)std::_Exit(71);
        int threads=0; while(auto* e=readdir(tasks))if(e->d_name[0]!='.')threads++;
        closedir(tasks);if(threads!=1)std::_Exit(71);
        for(auto& seat:seats)for(auto& eval:seat->evaluators)eval->shutdown();
        pid_t child=fork();
        if(child<0)std::_Exit(71);
        if(!child){if(setsid()<0)std::_Exit(71);close(wire);wire=spare;}
        else close(spare);
        branched=true;fingerprint_pending=true;
        for(auto& seat:seats)for(auto& eval:seat->evaluators)eval->restart();
        std::ostringstream state;
        state<<getpid()<<" "<<turn<<" "<<distinct<<" "<<sample.salt;
        for(auto& a:seats){
            auto rng=a->rng;
            state<<" "<<a->history<<" "<<a->belief.states.size()<<" "<<a->search->roots.size()
                 <<" "<<a->search->infos.size()<<" "<<a->search->iterations<<" "<<rng();
            for(auto& eval:a->evaluators)state<<" "<<eval->cache.size();
        }
        send_line("FORK "+state.str());
        auto command=read_line();
        if(command.rfind("GO ",0))std::_Exit(71);
        size_t width=std::stoull(command.substr(3));
        if(width<baseline||width>pool.capacity)std::_Exit(71);
        pool.overflow_sample=sample.limit=seats[turn]->options.overflow_sample=width;
        fork_paused_seconds+=now()-pause_start;
    }catch(...){std::_Exit(71);}
}
}
int main(int argc,char** argv){
    if(argc!=9)return 64;
    std::signal(SIGPIPE,SIG_IGN);initialize();
    wire=std::stoi(argv[1]);spare=std::stoi(argv[2]);
    for(int fd:{wire,spare})if(fcntl(fd,F_SETFD,FD_CLOEXEC)<0)return 70;
    Options opt;opt.engine=argv[3];opt.seed=std::stoull(argv[4]);opt.capacity=std::stoull(argv[5]);
    opt.overflow_sample=baseline=std::stoull(argv[6]);opt.rounds=std::stoi(argv[7]);
    opt.worlds=std::stoull(argv[8]);opt.paper_v2=true;opt.parallel=!opt.rounds;
    try{
        seats[0]=std::make_unique<Agent>(true,opt);opt.seed+=1000000;
        seats[1]=std::make_unique<Agent>(false,opt);
        overflow_boundary=boundary;overflow_committed=sample_committed;
        send_line("READY");
        for(;;){
            auto cmd=read_line();if(cmd=="QUIT")return 0;
            double bank;size_t count;std::istringstream in(cmd);
            if(!(in>>turn>>bank>>count)||turn<0||turn>1||count>2)return 70;
            auto& a=*seats[turn];
            for(size_t i=0;i<count;i++){auto view=read_line();if(view.size()!=64)return 70;a.observe(view);}
            try{
                auto move=a.choose(bank);a.record_move(move);
                a.last_metrics.text("move",uci(move));
                a.last_metrics.text("firstSampleDigest",retained_digest);
                send_line("MOVE "+a.last_metrics.json());
            }catch(const std::exception& e){send_line("BOT_ERROR "+std::string(e.what()));return 0;}
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 70;}
}
