// Included after belief.cpp. The owning worker exports a completed private endpoint.
#pragma once
#include <sys/stat.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <fstream>
#include <functional>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <vector>
#include <cstring>

namespace checkpoint {
struct Record {
    std::array<uint64_t, 6> pieces;
    std::array<uint64_t, 2> colors;
    uint64_t promoted, rights;
    int32_t halfmove, fullmove, ep, turn;
};
static_assert(sizeof(Record) == 96, "checkpoint board format");
struct Header {
    uint64_t magic, turn, side, started, pending, boards, event_bytes;
};
constexpr uint64_t format = 0x46574f3643500001ULL;

inline Record encode(const State& s) {
    return {s.pieces, s.colors, s.promoted, s.rights, s.halfmove, s.fullmove, s.ep, s.turn};
}
inline State decode(const Record& r) {
    State s;
    s.pieces=r.pieces; s.colors=r.colors; s.promoted=r.promoted; s.rights=r.rights;
    s.halfmove=r.halfmove; s.fullmove=r.fullmove; s.ep=r.ep; s.turn=r.turn;
    return s;
}

class Fd {
public:
    int value;
    explicit Fd(int fd): value(fd) {}
    ~Fd() { if (value >= 0) ::close(value); }
    Fd(const Fd&) = delete;
};

inline void write_all(int fd, const void* data, size_t n) {
    auto p=static_cast<const char*>(data);
    while(n){
        ssize_t count=::write(fd,p,n);
        if(count<0 && errno==EINTR) continue;
        if(count<=0) throw std::runtime_error("checkpoint write failed");
        p+=count; n-=count;
    }
}

inline std::string publish(const std::string& path, size_t budget, uint64_t turn,
                           const Pool& pool, const std::vector<std::string>& events) {
    if(!pool.started || pool.pending || pool.states.empty()) return "no-endpoint";
    std::string history;
    for(const auto& event:events){history+=event;history+='\n';}
    const size_t fixed=sizeof(Header)+history.size();
    if(fixed>budget || pool.states.size()>(budget-fixed)/sizeof(Record)) return "budget";
    const std::string temp=path+".part";
    Fd fd(::open(temp.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0600));
    if(fd.value<0) throw std::runtime_error("cannot create checkpoint");
    try {
        const Header h{format,turn,uint64_t(pool.side),uint64_t(pool.started),uint64_t(pool.pending),
                       pool.states.size(),history.size()};
        write_all(fd.value,&h,sizeof(h));
        std::array<Record,256> buffer;
        for(size_t start=0;start<pool.states.size();start+=buffer.size()){
            size_t count=std::min(buffer.size(),pool.states.size()-start);
            for(size_t i=0;i<count;++i) buffer[i]=encode(pool.states[start+i]);
            write_all(fd.value,buffer.data(),count*sizeof(Record));
        }
        write_all(fd.value,history.data(),history.size());
        if(::fchmod(fd.value,0400)!=0) throw std::runtime_error("checkpoint chmod failed");
        int closed=::close(fd.value); fd.value=-1;
        if(closed!=0) throw std::runtime_error("checkpoint close failed");
        if(::link(temp.c_str(),path.c_str())!=0){
            if(errno!=EEXIST) throw std::runtime_error("checkpoint publish failed");
            ::unlink(temp.c_str());
            return "exists";
        }
    } catch(...) {::unlink(temp.c_str());throw;}
    ::unlink(temp.c_str());
    return "published";
}

class Mapped {
    void* mapping=MAP_FAILED;
    size_t bytes=0;
    Header h{};
public:
    std::vector<std::string> events;
    Mapped(const std::string& path, bool side, uint64_t turn, size_t budget){
        Fd fd(::open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW));
        struct stat st{};
        if(fd.value<0 || ::fstat(fd.value,&st) || !S_ISREG(st.st_mode) ||
           st.st_uid!=::getuid() || (st.st_mode & 0222) || st.st_size<off_t(sizeof(Header)) ||
           uint64_t(st.st_size)>budget) throw std::runtime_error("invalid checkpoint file");
        bytes=size_t(st.st_size);
        if(::pread(fd.value,&h,sizeof(h),0)!=ssize_t(sizeof(h)) || h.magic!=format ||
           h.side!=uint64_t(side) || h.turn!=turn || !turn || h.started!=1 || h.pending!=0 ||
           !h.boards || h.boards>(bytes-sizeof(h))/sizeof(Record) ||
           bytes-sizeof(h)-h.boards*sizeof(Record)!=h.event_bytes) throw std::runtime_error("invalid checkpoint header");
        void* view=::mmap(nullptr,bytes,PROT_READ,MAP_PRIVATE,fd.value,0);
        if(view==MAP_FAILED) throw std::runtime_error("cannot map checkpoint");
        try {
            auto tail=static_cast<const char*>(view)+bytes-h.event_bytes;
            std::istringstream in(std::string(tail,h.event_bytes));
            std::string e;
            while(std::getline(in,e)) events.push_back(e);
            if(events.size()!=3*turn-(side?2:1)) throw std::runtime_error("incorrect history length");
            size_t index=0;
            for(uint64_t t=1;t<=turn;++t){
                if(t>1){const auto& action=events.at(index++);if(action.rfind("a:",0)!=0 ||
                    (action.size()!=6 && action.size()!=7)) throw std::runtime_error("invalid action");}
                for(int v=0;v<(t==1 && side?1:2);++v){
                    const auto& obs=events.at(index++);
                    if(obs.rfind("o:",0)!=0 || obs.size()!=66) throw std::runtime_error("invalid private view");
                }
            }
        } catch(...) {::munmap(view,bytes);throw;}
        mapping=view;
    }
    ~Mapped(){if(mapping!=MAP_FAILED)::munmap(mapping,bytes);}
    Mapped(const Mapped&) = delete;
    size_t size() const {return h.boards;}
    State at(size_t i) const {
        if(i>=size()) throw std::out_of_range("checkpoint board index");
        Record r;
        std::memcpy(&r,static_cast<const char*>(mapping)+sizeof(h)+i*sizeof(r),sizeof(r));
        return decode(r);
    }
};
}
