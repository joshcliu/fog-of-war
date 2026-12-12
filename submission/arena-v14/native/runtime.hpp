// Runtime shared by the native reference and adaptive agents.
#pragma once
#include <atomic>
#include <cerrno>
#include <cmath>
#include <condition_variable>
#include <csignal>
#include <deque>
#include <fcntl.h>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <numeric>
#include <optional>
#include <poll.h>
#include <random>
#include <spawn.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>
#include <unordered_map>
#include "fog_evaluator.hpp"
#include "fog_value.hpp"
extern char** environ;

namespace obscuro {
using Vec = std::vector<double>;
using Hist = uint64_t;
using RNG = std::mt19937_64;
constexpr double infinity = std::numeric_limits<double>::infinity();
inline double now() { return std::chrono::duration<double>(Clock::now().time_since_epoch()).count(); }
struct Deadline : std::runtime_error { using std::runtime_error::runtime_error; };
inline void check_time(double deadline) { if(now() >= deadline) throw Deadline("Search deadline"); }
inline Vec normalized(Vec v) {
    if(v.empty()) throw std::runtime_error("Empty distribution");
    double total=std::accumulate(v.begin(),v.end(),0.);
    for(auto& p:v) p=total>0?p/total:1./v.size();
    return v;
}
inline size_t draw(const Vec& v,RNG& rng) {
    double target=std::generate_canonical<double,53>(rng)*std::accumulate(v.begin(),v.end(),0.);
    for(size_t i=0;i<v.size();i++) if((target-=v[i])<0) return i;
    return v.size()-1;
}
inline double dot(const Vec& a,const Vec& b) {
    return std::inner_product(a.begin(),a.end(),b.begin(),0.);
}
inline std::string quote(const std::string& s) {
    std::ostringstream out;out<<'"';
    for(unsigned char c:s) {
        if(c=='"'||c=='\\') out<<'\\'<<c;
        else if(c<32) out<<"\\u"<<std::hex<<std::setw(4)<<std::setfill('0')<<int(c)<<std::dec;
        else out<<c;
    }out<<'"';return out.str();
}
inline std::string number(double x) {
    if(!std::isfinite(x)) throw std::runtime_error("Non-finite diagnostic");
    std::ostringstream s;s<<std::setprecision(17)<<x;return s.str();
}
inline std::string array_json(const Vec& v) {
    std::string s="[";for(size_t i=0;i<v.size();i++){if(i)s+=",";s+=number(v[i]);}return s+"]";
}
struct Metrics {
    std::map<std::string,std::string> fields;
    void set(const std::string& k,double v){fields[k]=number(v);}
    void flag(const std::string& k,bool v){fields[k]=v?"true":"false";}
    void text(const std::string& k,const std::string& v){fields[k]=quote(v);}
    std::string json() const {
        std::string s="{";bool first=true;
        for(auto& [k,v]:fields){if(!first)s+=",";first=false;s+=quote(k)+":"+v;}return s+"}";
    }
};
inline std::vector<Move> actions(const State& s) {
    std::vector<Move> result;moves(s,s.turn,[&](Move m){result.push_back(m);});
    std::sort(result.begin(),result.end(),[](Move a,Move b){return uci(a)<uci(b);});
    return result;
}
inline int ply(const State& s){return 2*(s.fullmove-1)+!s.turn;}
inline std::optional<double> terminal(const State& s) {
    U king=s.pieces[5]&s.colors[!s.turn];
    if(!king||attacked(s,__builtin_ctzll(king),s.turn))return s.turn?1.:-1.;
    if(s.halfmove>=100)return 0.;
    bool any=false;moves(s,s.turn,[&](Move){any=true;});
    if(!any)return s.turn?-1.:1.;
    return {};
}
inline State repetition_key(State s) {
    bool ep=false;
    if(s.ep>=0) moves(s,s.turn,[&](Move m){
        ep |= s.kind(m.from)==0 && m.to==s.ep && !(s.occupied()&bit(m.to)) && m.from%8!=m.to%8;
    });
    if(!ep)s.ep=-1;
    s.halfmove=0;s.fullmove=1;s.promoted=0;return s;
}
struct Trail {
    State position;
    std::shared_ptr<const Trail> previous;
    int depth=0;
};
inline bool repeated(const std::shared_ptr<const Trail>& trail) {
    if(!trail||trail->depth<4)return false;
    State key=repetition_key(trail->position);int count=1;
    auto prev=trail->previous;
    for(int i=0;prev&&i<trail->position.halfmove;i++,prev=prev->previous)
        if(repetition_key(prev->position)==key && ++count==3)return true;
    return false;
}
// Lazy Fisher-Yates: O(k) auxiliary memory, including for million-state beliefs.
template<class Accept> inline std::vector<size_t> sample_indices(size_t size,size_t count,RNG& rng,Accept accept) {
    std::unordered_map<size_t,size_t> swaps;
    std::vector<size_t> selected;
    for(size_t i=0;i<size&&selected.size()<count;i++){
        size_t j=std::uniform_int_distribution<size_t>(i,size-1)(rng);
        size_t picked=swaps.count(j)?swaps[j]:j;
        swaps[j]=swaps.count(i)?swaps[i]:i;swaps.erase(i);
        if(accept(picked))selected.push_back(picked);
    }return selected;
}
inline std::vector<size_t> sample_indices(size_t size,size_t count,RNG& rng) {
    return sample_indices(size,count,rng,[](size_t){return true;});
}

// Each evaluator owns one UCI process. No Python wrapper or chess library is used.
class Evaluator {
    std::string path,buffer;
    std::optional<FogValueModel> fog_model;
    pid_t pid=-1;
    int input=-1,output=-1;
    void send(const std::string& line) {
        std::string data=line+"\n";size_t at=0;
        while(at<data.size()){
            auto n=::write(input,data.data()+at,data.size()-at);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)throw std::runtime_error("Stockfish pipe closed");
            at+=size_t(n);
        }
    }
    std::string read_line(double deadline) {
        while(true){
            auto e=buffer.find('\n');
            if(e!=std::string::npos){auto line=buffer.substr(0,e);buffer.erase(0,e+1);return line;}
            double remaining=deadline-now();
            if(remaining<=0)throw Deadline("Stockfish deadline");
            pollfd fd{output,POLLIN,0};
            int rc=::poll(&fd,1,int(std::min(remaining*1000+1,10000.)));
            if(rc<0&&errno==EINTR)continue;
            if(rc<0)throw std::runtime_error("Stockfish poll failed");
            if(!rc)continue;
            char block[8192];auto n=::read(output,block,sizeof(block));
            if(n<0&&errno==EINTR)continue;
            if(n<=0)throw std::runtime_error("Stockfish exited");
            buffer.append(block,size_t(n));
        }
    }
    void start(double deadline=infinity) {
        check_time(deadline);
        int in[2],out[2];
        if(pipe(in))throw std::runtime_error("Cannot create UCI pipe");
        if(pipe(out)){close(in[0]);close(in[1]);throw std::runtime_error("Cannot create UCI pipe");}
        // CLOEXEC on all parent ends prevents another engine inheriting them.
        for(int fd:{in[0],in[1],out[0],out[1]})fcntl(fd,F_SETFD,FD_CLOEXEC);
        posix_spawn_file_actions_t fa;posix_spawn_file_actions_init(&fa);
        posix_spawn_file_actions_adddup2(&fa,in[0],STDIN_FILENO);
        posix_spawn_file_actions_adddup2(&fa,out[1],STDOUT_FILENO);
        posix_spawn_file_actions_addopen(&fa,STDERR_FILENO,"/dev/null",O_WRONLY,0);
        for(int fd:{in[0],in[1],out[0],out[1]})posix_spawn_file_actions_addclose(&fa,fd);
        char* argv[]={const_cast<char*>(path.c_str()),nullptr};
        int rc=posix_spawn(&pid,path.c_str(),&fa,nullptr,argv,environ);
        posix_spawn_file_actions_destroy(&fa);
        close(in[0]);close(out[1]);
        if(rc){close(in[1]);close(out[0]);pid=-1;throw std::runtime_error("Cannot start Stockfish: "+path);}
        input=in[1];output=out[0];buffer.clear();
        try {
            send("uci");bool version=false;double end=std::min(now()+10,deadline);
            while(true){auto line=read_line(end);if(line=="id name Stockfish 14")version=true;if(line=="uciok")break;}
            if(!version)throw std::runtime_error("Requires Stockfish 14");
            send("setoption name Threads value 1");
            send("setoption name Hash value 16");
            send("ucinewgame");send("isready");
            while(read_line(end)!="readyok"){}
        }catch(...){shutdown();throw;}
    }
    std::map<std::string,double> analyse(State state,int multipv,double deadline, std::optional<double>* terminal_leaf=nullptr) {
        if(terminal_leaf)terminal_leaf->reset();
        check_time(deadline);
        if(pid<0)start(deadline);
        try {
            send("setoption name MultiPV value "+std::to_string(multipv));
            // Stockfish takes ordinary FEN, not python-chess's promoted markers.
            std::string fen=to_fen(state);fen.erase(std::remove(fen.begin(),fen.end(),'~'),fen.end());
            {static const char* command=std::getenv("FOW_EVAL_COMMAND");
             send("position fen "+fen);send(multipv>1&&command?command:"go depth 1");calls++;}
            std::map<std::string,double> scores;
            std::optional<double> last_no_pv;
            bool no_legal_root=false;
            double end=std::min(deadline,now()+timeout);
            while(true){
                auto line=read_line(end);
                if(line.rfind("bestmove ",0)==0){
                    std::istringstream response(line);
                    std::string label, move;
                    response>>label>>move;
                    no_legal_root=move=="(none)"||move=="0000";
                    break;
                }
                if(line.rfind("info ",0)!=0)continue;
                std::istringstream in(line);std::string token,move;std::optional<double> score;
                while(in>>token){
                    if(token=="score"){
                        std::string kind;int v;if(!(in>>kind>>v))break;
                        if(kind=="cp")score=v;
                        if(kind=="mate")score=v>0?100000.:-100000.;
                    }else if(token=="pv"){in>>move;break;}
                }
                if(score){
                    const double white_value=std::tanh(*score*(state.turn?1:-1)/600.);
                    if(!move.empty())scores[move]=white_value;
                    else if(terminal_leaf)last_no_pv=white_value;
                }
            }
            if(terminal_leaf&&no_legal_root&&scores.empty()&&last_no_pv)
                *terminal_leaf=last_no_pv;
            return scores;
        }catch(...){
            // An interrupted UCI transaction must never contaminate the next search.
            shutdown();throw;
        }
    }
public:
    uint64_t calls=0,castle_fallbacks=0,castle_terminal_leaves=0;
    bool repair_castle_leaf=[](){
        const char* flag=std::getenv("FOW_CASTLE_NO_PV");
        return flag&&std::string(flag)=="1";
    }();
    // Deep check: a fixed-depth search of one position; its value for White in the units of the leaf values.
    std::optional<double> deep(const State& state,int depth,double deadline) {
        check_time(deadline);
        if(pid<0)start(deadline);
        try{
            send("setoption name MultiPV value 1");
            std::string fen=to_fen(state);fen.erase(std::remove(fen.begin(),fen.end(),'~'),fen.end());
            send("position fen "+fen);send("go depth "+std::to_string(depth));calls++;
            std::optional<double> score;
            while(true){
                auto line=read_line(deadline);
                if(line.rfind("bestmove ",0)==0)break;
                if(line.rfind("info ",0)!=0)continue;
                std::istringstream in(line);std::string token;
                while(in>>token)if(token=="score"){
                    std::string kind;int v;in>>kind>>v;
                    if(kind=="cp")score=v;
                    if(kind=="mate")score=v>0?100000.:-100000.;
                    break;
                }
            }
            if(!score)return {};
            return std::tanh(*score*(state.turn?1:-1)/600.);
        }catch(...){shutdown();throw;}
    }
    double timeout=10.;
    bool zero=false; // Deterministic evaluator for differential fixtures only.
    std::unordered_map<std::string,std::map<std::string,double>> cache;
    explicit Evaluator(std::string engine,bool mock=false):path(std::move(engine)),zero(mock){if(!zero)start();}
    void load_fog_model(const std::string& model_path,double blend=0.15) {
        fog_model=FogValueModel::load(model_path,blend);
    }
    Evaluator(const Evaluator&)=delete;
    ~Evaluator(){shutdown();}
    void restart(double deadline=infinity){if(!zero&&pid<0)start(deadline);}
    void shutdown() noexcept {
        if(input>=0){close(input);input=-1;}if(output>=0){close(output);output=-1;}
        if(pid>0){kill(pid,SIGKILL);while(waitpid(pid,nullptr,0)<0&&errno==EINTR){}pid=-1;}
    }
    Vec children(const State& board,const std::vector<Move>& moves_,const std::vector<State>& children_,double deadline=infinity) {
        Vec values;std::vector<size_t> unknown;
        for(size_t i=0;i<children_.size();i++){
            auto t=terminal(children_[i]);values.push_back(t.value_or(0.));
            if(!t)unknown.push_back(i);
        }
        if(unknown.empty()||zero)return values;
        auto key=to_fen(board);auto entry=cache.find(key);
        if(entry==cache.end()){
            // Stockfish clamps MultiPV to its legal move count. 256 exceeds the
            // maximum for standard chess and matches evaluating all legal moves.
            auto scores=analyse(board,256,deadline);
            if(cache.size()>20000)cache.clear();
            entry=cache.emplace(key,std::move(scores)).first;
        }
        for(auto i:unknown){
            auto text=uci(moves_[i]);auto& found=entry->second;
            if(!found.count(text)){
                if(board.kind(moves_[i].from)!=5||std::abs(moves_[i].to-moves_[i].from)!=2)
                    throw std::runtime_error("Stockfish omitted nonterminal move "+text);
                std::optional<double> terminal_leaf;
                auto scores=analyse(children_[i],1,deadline,repair_castle_leaf?&terminal_leaf:nullptr);
                castle_fallbacks++;
                if(!scores.empty())found[text]=scores.begin()->second;
                else if(terminal_leaf){
                    // Orthodox terminality supplies a leaf score; FoW play may continue.
                    found[text]=*terminal_leaf;++castle_terminal_leaves;
                }else throw std::runtime_error("Empty castling evaluation");
            }
            values[i]=found.at(text);
            if(fog_model)values[i]=fog_model->predict(children_[i],values[i]);
        }return values;
    }
};
}
