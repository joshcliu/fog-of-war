// Only linked into the diagnostic worker. The two branches never call an engine.
#include <sys/wait.h>
#include <sys/resource.h>
#include <cerrno>
#include <cstring>

struct Signature {
    uint64_t hash=14695981039346656037ULL;
    void word(uint64_t value) { hash^=value; hash*=1099511628211ULL; }
    void scalar(double x) { uint64_t bits; std::memcpy(&bits,&x,sizeof(x)); word(bits); }
    void vec(const Vec& xs) { word(xs.size()); for(double x:xs)scalar(x); }
    void regret(const PRM& r) { vec(r.q);vec(r.pred);vec(r.strategy);word(r.updates); }
    void info(const Info& i) {
        word(i.identity.first);word(i.identity.second);regret(i.rm);
        vec(i.cf_values);vec(i.utilities);vec(i.count);vec(i.mean);vec(i.m2);vec(i.selected);word(i.visits);
    }
};

uint64_t solver_signature(const Search& s) {
    Signature sig;
    sig.word(s.iterations);sig.scalar(s.pmax);sig.word(s.infos.size());
    for(const auto& entry:s.infos)sig.info(*entry.second);
    sig.info(*s.selector);
    for(const auto& g:s.groups){
        sig.regret(g.enter);sig.scalar(g.value);sig.scalar(g.alt);sig.scalar(g.prior);sig.scalar(g.reach);sig.vec(g.chance);
    }
    return sig.hash;
}

double user_cpu(){
    struct rusage r{};
    if(getrusage(RUSAGE_SELF,&r))throw std::runtime_error("getrusage");
    return r.ru_utime.tv_sec+1.e-6*r.ru_utime.tv_usec;
}

void measure_passes(Search& s,const std::string& order){
    if(order!="ABBA" && order!="BAAB")throw std::runtime_error("Unknown measurement order");
    const uint64_t before=solver_signature(s);
    std::cout.flush();std::cerr.flush();
    for(char version:order){
        pid_t pid=fork();
        if(pid<0) throw std::runtime_error("fork failed");
        if(pid==0){
            try {
                s.fused_root_values=version=='B';s.hard_deadline=infinity;
                for(int i=0;i<4;++i)s.iteration();
                auto warm=solver_signature(s);
                double wall=now(),cpu=user_cpu();
                for(int i=0;i<40;++i)s.iteration();
                cpu=user_cpu()-cpu;wall=now()-wall;
                Metrics m;m.text("version",std::string(1,version));m.text("before",std::to_string(before));
                m.text("warm",std::to_string(warm));m.text("after",std::to_string(solver_signature(s)));
                m.set("cpu",cpu);m.set("wall",wall);m.set("groups",s.groups.size());m.set("infos",s.infos.size());
                m.set("nodes",Node::live.load());std::cout<<m.json()<<std::endl;_exit(0);
            }catch(...){_exit(3);}
        }
        int status;pid_t ended;
        do{ended=waitpid(pid,&status,0);}while(ended<0&&errno==EINTR);
        if(ended!=pid||!WIFEXITED(status)||WEXITSTATUS(status)!=0)throw std::runtime_error("solver clone failed");
    }
    if(solver_signature(s)!=before)throw std::runtime_error("parent search changed");
    std::cout<<"{\"labComplete\":true}"<<std::endl;
}
