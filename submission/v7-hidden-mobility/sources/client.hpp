#pragma once
#include "runtime.hpp"
#include <sys/socket.h>

namespace obscuro {
using Placement = std::array<U,6>;

inline Placement enemy_placement(const State& board,bool side) {
    Placement result;
    for(size_t i=0;i<result.size();++i) result[i]=board.pieces[i]&board.colors[!side];
    return result;
}

inline std::string placement_wire(const Placement& placement,bool white) {
    std::string result(64,'0');
    for(size_t i=0;i<placement.size();++i){
        for(U mask=placement[i];mask;mask&=mask-1)
            result[__builtin_ctzll(mask)^(white?0:56)]=char('1'+i);
    }
    return result;
}

struct PriorTimeout {};
struct PriorInvalid {};

class PlacementClient {
    int fd=-1;
    pid_t pid=-1;
    bool side;
    size_t acknowledged=0, sent_endpoint=0, written=0, expected_scores=0;
    std::string request, received;

    void wait_for(short event,double end) {
        for(;;){
            const double ms=(end-now())*1000;
            if(ms<=0) throw PriorTimeout{};
            pollfd descriptor{fd,event,0};
            int count=poll(&descriptor,1,int(std::ceil(ms)));
            if(count>0 && descriptor.revents&event) return;
            if(count==0) throw PriorTimeout{};
            if(count<0 && errno==EINTR) continue;
            throw std::runtime_error("placement worker socket closed");
        }
    }
    std::string read_line(double end) {
        while(received.find('\n')==std::string::npos){
            wait_for(POLLIN,end);
            char chunk[8192];
            ssize_t n=recv(fd,chunk,sizeof(chunk),0);
            if(n<0 && (errno==EAGAIN||errno==EINTR)) continue;
            if(n<=0 || received.size()>65536) throw std::runtime_error("invalid placement response");
            received.append(chunk,size_t(n));
        }
        auto pos=received.find('\n');
        auto line=received.substr(0,pos);received.erase(0,pos+1);
        return line;
    }
    Vec finish_request(double end) {
        while(written<request.size()){
            wait_for(POLLOUT,end);
            ssize_t n=send(fd,request.data()+written,request.size()-written,0);
            if(n<0 && (errno==EAGAIN||errno==EINTR)) continue;
            if(n<=0) throw std::runtime_error("placement worker write failed");
            written+=size_t(n);
        }
        auto line=read_line(end);
        request.clear();
        std::istringstream in(line);
        size_t offset;
        std::string first;
        if(!(in>>offset>>first) || offset!=sent_endpoint) throw std::runtime_error("placement offset mismatch");
        acknowledged=offset;
        if(first=="expired") throw PriorTimeout{};
        if(first=="invalid") throw PriorInvalid{};
        auto split=line.find(' ');
        std::istringstream values(line.substr(split+1));
        Vec scores;
        double x;
        while(values>>x){
            if(!std::isfinite(x)) throw PriorInvalid{};
            scores.push_back(x);
        }
        if(!values.eof()||scores.size()!=expected_scores) throw PriorInvalid{};
        return scores;
    }
    void close_child(){
        if(fd>=0){close(fd);fd=-1;}
        if(pid>0){
            kill(pid,SIGKILL);
            while(waitpid(pid,nullptr,0)<0 && errno==EINTR){}
            pid=-1;
        }
    }
public:
    std::vector<std::string> events;
    explicit PlacementClient(bool white):side(white) {
        const char* python=std::getenv("FOW_PRIOR_PYTHON");
        const char* script=std::getenv("FOW_PRIOR_SCRIPT");
        const char* model=std::getenv("FOW_PRIOR_MODEL");
        if(!python||!script||!model) throw std::runtime_error("missing placement worker configuration");
        int endpoints[2];
        if(socketpair(AF_UNIX,SOCK_STREAM,0,endpoints)) throw std::runtime_error("placement socketpair");
        fd=endpoints[0];
        // Future UCI children must not keep this socket alive.
        fcntl(fd,F_SETFD,FD_CLOEXEC);
        fcntl(fd,F_SETFL,fcntl(fd,F_GETFL)|O_NONBLOCK);
        signal(SIGPIPE,SIG_IGN);
        posix_spawn_file_actions_t fa;
        posix_spawn_file_actions_init(&fa);
        posix_spawn_file_actions_adddup2(&fa,endpoints[1],STDIN_FILENO);
        posix_spawn_file_actions_adddup2(&fa,endpoints[1],STDOUT_FILENO);
        for(int n:endpoints) posix_spawn_file_actions_addclose(&fa,n);
        const char* args[]={python,"-Bu",script,white?"w":"b",model,nullptr};
        int rc=posix_spawn(&pid,python,&fa,nullptr,const_cast<char**>(args),environ);
        posix_spawn_file_actions_destroy(&fa);
        close(endpoints[1]);
        try {
            if(rc){pid=-1;throw std::runtime_error("could not start placement worker");}
            if(read_line(now()+15)!="ready") throw std::runtime_error("placement worker startup failed");
        }catch(...){close_child();throw;}
    }
    ~PlacementClient(){close_child();}
    PlacementClient(const PlacementClient&)=delete;

    Vec evaluate(const std::vector<Placement>& keys,double end) {
        // Finish and discard an outstanding older decision. Its private updates
        // are still needed even when its scores arrived too late for that move.
        if(!request.empty()){
            try { finish_request(end); }
            catch(const PriorTimeout&){if(!request.empty()) throw;}
        }
        timespec stamp{};
        if(clock_gettime(CLOCK_MONOTONIC,&stamp)) throw std::runtime_error("placement monotonic clock");
        double monotonic_end=double(stamp.tv_sec)+stamp.tv_nsec*1e-9+end-now();
        sent_endpoint=events.size();
        std::ostringstream msg;
        msg<<acknowledged<<' '<<std::setprecision(17)<<monotonic_end<<' '<<sent_endpoint-acknowledged;
        for(size_t i=acknowledged;i<sent_endpoint;++i) msg<<' '<<events[i];
        for(auto& key:keys) msg<<' '<<placement_wire(key,side);
        msg<<'\n';request=msg.str();written=0;expected_scores=keys.size();
        return finish_request(end);
    }
};
} // namespace obscuro
