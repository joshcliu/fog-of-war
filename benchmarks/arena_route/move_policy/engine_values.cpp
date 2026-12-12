// The engine's value for every legal move of the positions extract.cpp wrote rows for, in the same order.
//
//   engine_values ENGINE OUT.f32 [FIRST_LINE LINES] < positions.tsv
//
// For each position (same skipping rules as extract.cpp) one float32 per legal move: the release engine's
// one-pass quiescence value of the move from the mover's side, tanh(centipawns / 600) as in the search; -1
// for a move that leaves the mover's king capturable, +1 for one that takes the king. Positions are read
// from standard input; FIRST_LINE and LINES select a slice of the input so that several copies can run side
// by side (their outputs concatenated in order line up with PREFIX.cand). Also writes OUT.f32.count with the
// number of positions and values written. EVAL_COMMAND in the environment replaces the engine request
// ("evalmoves"; for example "go depth 2", whose last reported value for each move is kept).
#include "belief.cpp"      // the worker's belief.cpp brings policy.hpp with it
#include <cmath>
#include <cstdio>
#include <iostream>
#include <map>
#include <signal.h>
#include <unistd.h>

struct Engine {
    FILE* in=nullptr;FILE* out=nullptr;pid_t pid=-1;
    explicit Engine(const char* path) {
        int to[2],from[2];
        if(pipe(to)||pipe(from))throw std::runtime_error("pipe");
        pid=fork();
        if(pid==0){
            dup2(to[0],0);dup2(from[1],1);close(to[1]);close(from[0]);
            execl(path,path,(char*)nullptr);_exit(127);
        }
        close(to[0]);close(from[1]);
        in=fdopen(to[1],"w");out=fdopen(from[0],"r");
        send("uci");send("setoption name Threads value 1");send("setoption name Hash value 16");
        send("setoption name MultiPV value 256");send("isready");
        char line[8192];
        while(std::fgets(line,sizeof line,out))if(!std::strncmp(line,"readyok",7))return;
        throw std::runtime_error("engine did not start");
    }
    void send(const std::string& text){std::fputs((text+"\n").c_str(),in);std::fflush(in);}
    std::map<std::string,double> values(const std::string& fen) {
        static const char* asked=std::getenv("EVAL_COMMAND");
        send("position fen "+fen);send(asked?asked:"evalmoves");
        std::map<std::string,double> scores;char line[8192];
        while(std::fgets(line,sizeof line,out)){
            if(!std::strncmp(line,"bestmove",8))return scores;
            if(std::strncmp(line,"info ",5))continue;
            std::istringstream text(line);std::string token,move,kind;double score=0.;bool have=false;
            while(text>>token){
                if(token=="score"){int v;text>>kind>>v;score=kind=="mate"?(v>0?1.:-1.):std::tanh(v/600.);have=true;}
                else if(token=="pv"){text>>move;break;}
            }
            if(have&&!move.empty())scores[move]=score;
        }
        throw std::runtime_error("engine stopped");
    }
    ~Engine(){if(in){send("quit");std::fclose(in);}if(out)std::fclose(out);}
};

int main(int argc,char** argv) {
    if(argc!=3&&argc!=5){std::fprintf(stderr,"usage: engine_values ENGINE OUT.f32 [FIRST_LINE LINES] < positions.tsv\n");return 2;}
    signal(SIGPIPE,SIG_IGN);
    initialize();
    const long first=argc==5?std::atol(argv[3]):0,limit=argc==5?std::atol(argv[4]):-1;
    Engine engine(argv[1]);
    FILE* out=std::fopen(argv[2],"wb");
    if(!out){std::perror("open");return 1;}
    std::string line;long number=-1,positions=0,written=0,missing=0;
    std::vector<float> row;
    while(std::getline(std::cin,line)){
        number++;
        if(number<first)continue;
        if(limit>=0&&number>=first+limit)break;
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos)continue;
        std::string fen;State s;std::vector<Move> list;
        try{
            fen=line.substr(0,a);
            s=from_fen(fen);
            Move played=parse_move(line.substr(a+1,b-a-1));
            std::stoi(line.substr(b+1));
            moves(s,s.turn,[&](Move m){list.push_back(m);});
            int index=-1;
            for(size_t i=0;i<list.size();i++)
                if(list[i].from==played.from&&list[i].to==played.to&&list[i].promotion==played.promotion)index=int(i);
            if(index<0||list.size()<2)continue;
        }catch(const std::exception&){continue;}      // as extract.cpp: the position is skipped
        row.assign(list.size(),0.f);
        U theirs=s.pieces[5]&s.colors[!s.turn];
        const bool takes=theirs&&attacked(s,__builtin_ctzll(theirs),s.turn);    // the mover can take the king
        std::map<std::string,double> scores;
        if(!takes)scores=engine.values(fen);
        for(size_t i=0;i<list.size();i++){
            State child=::apply(s,list[i]);
            U king=child.pieces[5]&child.colors[s.turn];
            if(!(child.pieces[5]&child.colors[!s.turn])){row[i]=1.f;continue;}
            if(!king||attacked(child,__builtin_ctzll(king),!s.turn)){row[i]=-1.f;continue;}
            auto found=scores.find(uci(list[i]));
            if(found==scores.end()){missing+=!takes;continue;}
            row[i]=float(found->second);
        }
        std::fwrite(row.data(),sizeof(float),row.size(),out);
        positions++;written+=long(row.size());
    }
    std::fclose(out);
    FILE* count=std::fopen((std::string(argv[2])+".count").c_str(),"w");
    if(count){std::fprintf(count,"%ld %ld %ld\n",positions,written,missing);std::fclose(count);}
    std::fprintf(stderr,"positions %ld, values %ld, moves the engine did not list %ld\n",positions,written,missing);
    return 0;
}
