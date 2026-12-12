// The engine's value of every legal move on the board as the mover can believe it to be, row for row with
// PREFIX.cand (engine_values.cpp values the same moves on the true board, where the mover would have to know
// where every man of the other side stands).
//
//   view_values ENGINE META.tsv OUT_PREFIX [FIRST_LINE LINES] < positions.tsv
//
// Two files, one float32 per legal move of every position extract.cpp keeps (same skipping rules, same order):
//   OUT_PREFIX.seen.f32   the other side's men the mover cannot see at this moment are taken off the board;
//   OUT_PREFIX.ghost.f32  every man of the other side stands where the mover last saw it (its starting square
//                         if it has not been seen since), and is taken off once the mover sees that square
//                         without it. policy::Ghost in the worker keeps the same record for every board.
// In both the other side's king stays on the board (on its true square when the mover has lost track of it),
// because the engine needs two kings. Values as in engine_values.cpp: the one-pass value of the move from the
// mover's side, tanh(centipawns / 600); -1 for a move that leaves the mover's king capturable on that board,
// +1 for one that takes the king. META.tsv (game number first on each line) marks where games begin. Every
// line is read so that the record of what each side has seen is right; FIRST_LINE and LINES select the lines
// whose values are written, so several copies can run side by side (outputs concatenated in order).
#include "belief.cpp"      // the worker's belief.cpp brings policy.hpp with it
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <signal.h>
#include <unistd.h>

struct Engine {
    FILE* in=nullptr;FILE* out=nullptr;pid_t pid=-1;std::string path;
    explicit Engine(const char* p):path(p){start();}
    void start() {
        int to[2],from[2];
        if(pipe(to)||pipe(from))throw std::runtime_error("pipe");
        pid=fork();
        if(pid==0){
            dup2(to[0],0);dup2(from[1],1);close(to[1]);close(from[0]);
            execl(path.c_str(),path.c_str(),(char*)nullptr);_exit(127);
        }
        close(to[0]);close(from[1]);
        in=fdopen(to[1],"w");out=fdopen(from[0],"r");
        send("uci");send("setoption name Threads value 1");send("setoption name Hash value 16");
        send("setoption name MultiPV value 256");send("isready");
        char line[8192];
        while(std::fgets(line,sizeof line,out))if(!std::strncmp(line,"readyok",7))return;
        throw std::runtime_error("engine did not start");
    }
    void stop(){if(in){std::fclose(in);in=nullptr;}if(out){std::fclose(out);out=nullptr;}if(pid>0){kill(pid,SIGKILL);pid=-1;}}
    void send(const std::string& text){std::fputs((text+"\n").c_str(),in);std::fflush(in);}
    std::map<std::string,double> values(const std::string& fen) {
        send("position fen "+fen);send("evalmoves");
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
    ~Engine(){if(in)send("quit");stop();}
};

// What one side knows of the other's men: where each stands and where the other side believes it stands.
struct Men {
    int square[16],believed[16],count=0;
    void start(const State& s,bool side) {
        count=0;U men=s.colors[side];
        while(men&&count<16){int q=pop(men);square[count]=q;believed[count]=q;count++;}
    }
    bool fits(const State& s,bool side) const {
        U men=0;
        for(int i=0;i<count;i++)if(square[i]>=0)men|=bit(square[i]);
        return men==s.colors[side];
    }
    // The other side looks at the board: a man it sees is where it is, a believed square it sees without the man is given up.
    void look(U seen) {
        for(int i=0;i<count;i++){
            if(square[i]<0)continue;
            if(seen&bit(square[i]))believed[i]=square[i];
            else if(believed[i]>=0&&(seen&bit(believed[i])))believed[i]=-1;
        }
    }
    void moved(int from,int to){for(int i=0;i<count;i++)if(square[i]==from){square[i]=to;return;}}
    void taken(int at){for(int i=0;i<count;i++)if(square[i]==at){square[i]=-1;believed[i]=-1;return;}}
};

// Castling rights and the en-passant square must agree with the men that are left on the board.
void tidy(State& g,bool mover) {
    for(bool side:{false,true}){
        int home=side?0:56;
        if(!(g.pieces[5]&g.colors[side]&bit(home+4)))g.rights&=~(U(255)<<home);
    }
    g.rights&=g.pieces[3];
    if(g.ep>=0){
        const int pawn=g.ep+(mover?-8:8);
        if(!(g.pieces[0]&g.colors[!mover]&bit(pawn)))g.ep=-1;
    }
}

int main(int argc,char** argv) {
    if(argc!=4&&argc!=6){std::fprintf(stderr,"usage: view_values ENGINE META.tsv OUT_PREFIX [FIRST_LINE LINES] < positions.tsv\n");return 2;}
    signal(SIGPIPE,SIG_IGN);
    initialize();
    const long first=argc==6?std::atol(argv[4]):0,limit=argc==6?std::atol(argv[5]):-1;
    Engine engine(argv[1]);
    std::ifstream meta(argv[2]);
    const std::string prefix=argv[3];
    FILE* out[2]={std::fopen((prefix+".seen.f32").c_str(),"wb"),std::fopen((prefix+".ghost.f32").c_str(),"wb")};
    if(!meta||!out[0]||!out[1]){std::perror("open");return 1;}
    std::string line,info;long number=-1,positions=0,written=0,missing[2]={0,0},restarts=0,resets=0,game=-1;
    long differs[2]={0,0},unseen=0,astray=0,men_total=0;
    Men men[2];
    std::vector<float> row;
    while(std::getline(std::cin,line)&&std::getline(meta,info)){
        number++;
        if(limit>=0&&number>=first+limit)break;
        const long g=std::stol(info.substr(0,info.find('\t')));
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos)continue;
        State s;Move played{};
        try{s=from_fen(line.substr(0,a));played=parse_move(line.substr(a+1,b-a-1));}
        catch(const std::exception&){game=-1;continue;}
        if(g!=game||!men[0].fits(s,false)||!men[1].fits(s,true)){
            resets+=g==game;game=g;
            men[0].start(s,false);men[1].start(s,true);
        }
        const bool mover=s.turn;
        // Both sides look at this board: the mover before it moves, the other side after the move it has just made.
        const U sight[2]={visible(s,false),visible(s,true)};
        men[1].look(sight[0]);men[0].look(sight[1]);
        if(number>=first){
            std::vector<Move> list;
            moves(s,s.turn,[&](Move m){list.push_back(m);});
            int index=-1;
            for(size_t i=0;i<list.size();i++)
                if(list[i].from==played.from&&list[i].to==played.to&&list[i].promotion==played.promotion)index=int(i);
            bool keep=index>=0&&list.size()>=2;
            if(keep){try{std::stoi(line.substr(b+1));}catch(const std::exception&){keep=false;}}
            if(keep){
                const Men& theirs=men[!mover];
                State board[2]={s,s};
                // seen: only what the mover sees now
                U hidden=s.colors[!mover]&~sight[mover]&~s.pieces[5];
                while(hidden)board[0].erase(pop(hidden));
                // ghost: where the mover last saw each man
                U all=s.colors[!mover];
                while(all)board[1].erase(pop(all));
                int king=-1;
                for(int i=0;i<theirs.count;i++){
                    if(theirs.square[i]<0)continue;
                    const int kind=s.kind(theirs.square[i]);
                    men_total++;unseen+=!(sight[mover]&bit(theirs.square[i]));
                    astray+=theirs.believed[i]>=0&&theirs.believed[i]!=theirs.square[i];
                    if(kind==5){king=theirs.believed[i]>=0?theirs.believed[i]:theirs.square[i];continue;}
                    if(theirs.believed[i]>=0)board[1].put(theirs.believed[i],kind,!mover);
                }
                if(king>=0){if(board[1].occupied()&bit(king))board[1].erase(king);board[1].put(king,5,!mover);}
                for(int k=0;k<2;k++){
                    State& view=board[k];
                    tidy(view,mover);
                    row.assign(list.size(),0.f);
                    U crown=view.pieces[5]&view.colors[!mover];
                    const bool takes=crown&&attacked(view,__builtin_ctzll(crown),mover);    // the mover can take the king
                    std::map<std::string,double> scores;
                    if(!takes&&crown){
                        try{scores=engine.values(to_fen(view));}
                        catch(const std::exception&){engine.stop();engine.start();restarts++;}
                    }
                    for(size_t i=0;i<list.size();i++){
                        State child=::apply(view,list[i]);
                        U own=child.pieces[5]&child.colors[mover];
                        if(!(child.pieces[5]&child.colors[!mover])){row[i]=1.f;continue;}
                        if(!own||attacked(child,__builtin_ctzll(own),!mover)){row[i]=-1.f;continue;}
                        auto found=scores.find(uci(list[i]));
                        if(found==scores.end()){missing[k]+=!takes;continue;}
                        row[i]=float(found->second);
                    }
                    std::fwrite(row.data(),sizeof(float),row.size(),out[k]);
                    differs[k]+=!(view==s);
                }
                positions++;written+=long(list.size());
            }
        }
        // The move: the mover's man goes to its new square, a man taken leaves the record.
        const int kind=s.kind(played.from);
        if(kind<0||!(s.colors[mover]&bit(played.from))){game=-1;continue;}
        if(s.colors[!mover]&bit(played.to))men[!mover].taken(played.to);
        else if(kind==0&&played.to==s.ep&&played.from%8!=played.to%8)men[!mover].taken(played.to+(mover?-8:8));
        men[mover].moved(played.from,played.to);
        if(kind==5&&std::abs(played.to-played.from)==2){
            const int rook=(mover?0:56)+(played.to>played.from?7:0);
            men[mover].moved(rook,(played.to+played.from)/2);
        }
    }
    std::fclose(out[0]);std::fclose(out[1]);
    FILE* count=std::fopen((prefix+".view.count").c_str(),"w");
    if(count){
        std::fprintf(count,"%ld %ld %ld %ld %ld %ld %ld %ld %ld %ld %ld\n",positions,written,missing[0],missing[1],restarts,resets,
                     differs[0],differs[1],men_total,unseen,astray);
        std::fclose(count);
    }
    std::fprintf(stderr,"positions %ld, values %ld; not listed by the engine: seen %ld, ghost %ld; engine restarts %ld; record restarted inside a game %ld\n"
                 "boards that differ from the true one: seen %ld, ghost %ld; of %ld men of the other side %ld unseen, %ld believed on a wrong square\n",
                 positions,written,missing[0],missing[1],restarts,resets,differs[0],differs[1],men_total,unseen,astray);
    return 0;
}
