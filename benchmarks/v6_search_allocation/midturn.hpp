// Laboratory transport for making independent copies of a quiescent native solve.
#pragma once
#include <dirent.h>
#include <iostream>
#include <cstdlib>
#include <cerrno>
#include <sys/wait.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
#ifdef __APPLE__
#include <libproc.h>
#endif

namespace allocation_lab {
inline bool armed=false;

inline bool single_thread(){
#ifdef __APPLE__
    proc_taskinfo t{};
    return proc_pidinfo(getpid(),PROC_PIDTASKINFO,0,&t,sizeof(t))==sizeof(t) && t.pti_threadnum==1;
#else
    DIR* dir=opendir("/proc/self/task");
    if(!dir)return false;
    int count=0;
    while(auto* entry=readdir(dir))count+=entry->d_name[0]!='.';
    closedir(dir);return count==1;
#endif
}

// The parent stays parked and may create several children before continuing.
// Engines are already closed. No thread, input packet or shared UCI pipe crosses this boundary.
inline std::string parked(const std::string& state){
    if(!single_thread())throw std::runtime_error("cannot copy an active native worker");
    std::cout<<"{\"parked\":true,\"state\":\""<<state<<"\"}"<<std::endl;
    std::vector<pid_t> children;
    std::string line;
    while(std::getline(std::cin,line)){
        if(line.rfind("RUN ",0)==0)return line.substr(4);
        if(line=="REAP"){
            for(pid_t id:children){
                int status;
                pid_t result;
                do{result=waitpid(id,&status,0);}while(result<0 && errno==EINTR);
                if(result!=id || !WIFEXITED(status) || WEXITSTATUS(status)!=0)
                    throw std::runtime_error("branch not closed cleanly");
            }
            children.clear();
            std::cout<<"{\"reaped\":true}"<<std::endl;
            continue;
        }
        if(line.rfind("COPY ",0)!=0 || children.size()>=16)throw std::runtime_error("bad fork request");
        const auto path=line.substr(5);
        sockaddr_un addr{};addr.sun_family=AF_UNIX;
        if(path.empty()||path.size()>=sizeof(addr.sun_path))throw std::runtime_error("invalid socket path");
        std::copy(path.begin(),path.end(),addr.sun_path);
        pid_t pid=fork();
        if(pid<0)throw std::runtime_error("fork failed");
        if(pid==0){
            if(setpgid(0,0))std::_Exit(71);
            int fd=socket(AF_UNIX,SOCK_STREAM,0);
            if(fd<0 || connect(fd,reinterpret_cast<sockaddr*>(&addr),sizeof(addr)) ||
               dup2(fd,STDIN_FILENO)<0 || dup2(fd,STDOUT_FILENO)<0)std::_Exit(71);
            close(fd);children.clear();std::cin.clear();std::cout.clear();
        }else children.push_back(pid);
        std::cout<<"{\"pid\":"<<(pid?pid:getpid())<<",\"state\":\""<<state<<"\"}"<<std::endl;
    }
    throw std::runtime_error("missing continuation command");
}
}
