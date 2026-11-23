// Lab worker protocol, compiled only into the research brain.
#include <dirent.h>
#include <sys/socket.h>
#include <sys/un.h>

using namespace obscuro;
namespace lab {
inline std::string signature(Agent* a, const Fallback& fallback, bool empty) {
    std::ostringstream out;
    auto random=fallback.rng;
    out<<empty<<' '<<fallback.rights<<' '<<fallback.previous<<' '<<fallback.current<<' '<<random();
    for(const auto& move:fallback.recent)out<<' '<<move;
    if(a){
        auto rng=a->rng; const auto& s=*a->search;
        out<<" / "<<a->history<<' '<<a->own_moves<<' '<<a->belief.overflow_updates<<' '
           <<s.roots.size()<<' '<<s.infos.size()<<' '<<s.iterations<<' '<<s.generation<<' '
           <<a->recall.links.size()<<' '<<rng();
        auto boards=[&](const auto& v){
            uint64_t h=1469598103934665603ULL;
            for(const auto& b:v)h=(h^Hash{}(b))*1099511628211ULL;
            out<<' '<<v.size()<<' '<<h;
        };
        boards(a->belief.states);boards(a->belief.spare_boards);
        if(a->spare){
            boards(a->spare->anchor.states);
            out<<' '<<a->spare->queue.size()<<' '<<a->spare->cursor.roots_seen;
        }
        for(auto& e:a->evaluators)out<<' '<<e->cache.size()<<' '<<e->calls;
    }
    return out.str();
}
inline void snapshot(const std::string& path,Agent* agent,const Fallback& fallback,bool empty){
    DIR* dir=opendir("/proc/self/task");
    if(!dir)throw std::runtime_error("cannot inspect Linux worker threads");
    int count=0;while(auto* entry=readdir(dir))count+=entry->d_name[0]!='.';
    closedir(dir);
    if(count!=1)throw std::runtime_error("attempted to fork a busy solver");
    if(agent)for(auto& e:agent->evaluators)e->shutdown();
    // All snapshots occur between messages. Both sides retain native evaluation caches
    // and restart the external, mutable UCI processes before either game clock runs.
    const pid_t child=fork();
    if(child<0)throw std::runtime_error("fork failed");
    if(!child){
        if(setpgid(0,0))std::_Exit(71);
        sockaddr_un addr{};addr.sun_family=AF_UNIX;
        if(path.size()>=sizeof(addr.sun_path))std::_Exit(71);
        std::copy(path.begin(),path.end(),addr.sun_path);
        int fd=socket(AF_UNIX,SOCK_STREAM,0);
        if(fd<0||connect(fd,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))||
           dup2(fd,STDIN_FILENO)<0||dup2(fd,STDOUT_FILENO)<0)std::_Exit(71);
        close(fd);std::cin.clear();std::cout.clear();
    }
    if(agent)for(auto& e:agent->evaluators)e->restart();
    std::cout<<"{\"pid\":"<<(child?child:getpid())<<",\"signature\":"
             <<quote(signature(agent,fallback,empty))<<"}"<<std::endl;
}
}
