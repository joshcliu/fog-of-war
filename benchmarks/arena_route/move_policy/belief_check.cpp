// Replays one player's side of saved games through the weighted belief update and reports, at each of
// that player's turns, how the true board stands among the compatible boards.
//
//   belief_check TABLE KEEP MIX [VERIFY] < events.txt
//
// TABLE is a fitted move-model table, "-" for a table of zeros (every move equally likely), or "plain"
// for the unweighted update (to compare its cost).
// KEEP is the number of boards kept after each update (0 = all); MIX the share of an even spread.
// With VERIFY=1 a second, plain belief is run alongside and the two sets of boards must be equal
// whenever nothing was trimmed.
//
// Input (see belief_events.py): "G id side" starts a game, "O view" is an observation, "A move" the
// player's own move, "T fen" the true board at the player's turn. "R move square" (see game_events.py)
// asks, before that move is played: for each of the player's pieces other than pawns and the king, on what
// share of the belief's weight and of its boards an enemy man attacks it once the move is made. It prints
// one line per piece: R, game, side, move number, square, piece, 1 if another own man guards it, the two
// shares, 1 if the piece stands on `square` (the square the opponent then captured on; -1 if none), boards.
// Output: one line per T: game, side, ply, boards, 1 if the true board is among them, its weight
// relative to an even share, the number of boards heavier than it, the effective number of boards
// (1 / sum of squared weights), the update seconds so far in the game, and then the chance that the
// true board is among the search boards under four ways of drawing them by weight: 256 by priority
// sampling; the 192 heaviest plus 64 sampled from the rest; 512 by priority sampling; the 384
// heaviest plus 128 sampled. Last, the share of the belief's weight, and of its boards, on which the
// player's own king is under attack at that turn.
//
// CHECK_DUMP=path writes, at every T line, boards of the belief for fitting a model of which one is true
// (rerank_fit.py): the CHECK_DUMP_TOP (192) heaviest, CHECK_DUMP_SAMPLE (64) drawn evenly from the rest, and the
// true board if it is tracked and not among those. Per turn a DumpHead, then that many DumpEntry records.
//
// With a worker that has engine values in its belief update (fast46 on): CHECK_ENGINE=path of the release engine
// turns them on for the CHECK_ENGINE_TOP (2000) heaviest boards, for at most CHECK_ENGINE_SECONDS (0.8) an update,
// on CHECK_ENGINE_THREADS (2) engine processes, with the term weights CHECK_ENGINE_TERMS (four numbers).
//
// CHECK_SHARP=1 appends to every T line: "S", the true board's share of the weight, the entropy of the weights
// (nats), and the sum over boards of share^p for p in .25 .5 .7 .85 1.15 1.3 1.5 2 (belief_sharpness.py).
//
// CHECK_KING=1 appends to every T line: "K", the share of the weight and of the boards on which the opponent's
// king stands on its true square, the share of the belief's favourite square for it, 1 if that is the true
// square, the number of squares the belief holds for it, the entropy over those squares (nats), and the true
// square (0 = a1; king_share_report.py); then "KS" and square:share for every square the belief gives the king
// more than 1e-5 (to the end of the line).
//
// CHECK_NET=socket (with a worker that has both engine values and move history in its belief update): the moves
// of the CHECK_NET_TOP (2000) heaviest boards are scored by net_server.py listening on that unix socket, over
// CHECK_NET_THREADS (16) connections, and the score is added to the table's. The network sees the board from the
// opponent's side with the eight moves before: the board's remembered opponent moves and our own last four.
// With CHECK_ENGINE as well, the engine terms are added on the same boards (one engine process a connection).
// At the end it reports how the network predicts the opponent's real moves on the true boards (a check of the
// plumbing: it should show the gain net_fit.py printed).
#include "belief.cpp"
#include <iostream>
#include <cmath>
#include <random>
#include <cstring>
#include <map>
#include <signal.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>

#ifdef FOW_ENGINE_BELIEF
// One engine process: its value of every legal move of a board, from the mover's side (as engine_values.cpp).
struct CheckEngine {
    FILE* in=nullptr;FILE* out=nullptr;
    explicit CheckEngine(const char* path) {
        int to[2],from[2];
        if(pipe(to)||pipe(from))throw std::runtime_error("pipe");
        if(fork()==0){dup2(to[0],0);dup2(from[1],1);close(to[1]);close(from[0]);execl(path,path,(char*)nullptr);_exit(127);}
        close(to[0]);close(from[1]);
        in=fdopen(to[1],"w");out=fdopen(from[0],"r");
        send("uci");send("setoption name Threads value 1");send("setoption name Hash value 16");
        send("setoption name MultiPV value 256");send("isready");
        char line[8192];
        while(std::fgets(line,sizeof line,out))if(!std::strncmp(line,"readyok",7))return;
        throw std::runtime_error("engine did not start");
    }
    void send(const std::string& text){std::fputs((text+"\n").c_str(),in);std::fflush(in);}
    bool values(const State& s,const std::vector<Move>& list,std::vector<float>& result) {
        U theirs=s.pieces[5]&s.colors[!s.turn];
        if(!theirs||attacked(s,__builtin_ctzll(theirs),s.turn))return false;       // the mover could take the king
        std::string fen=to_fen(s);fen.erase(std::remove(fen.begin(),fen.end(),'~'),fen.end());
        send("position fen "+fen);send("evalmoves");
        std::map<std::string,double> scores;char line[8192];bool finished=false;
        while(std::fgets(line,sizeof line,out)){
            if(!std::strncmp(line,"bestmove",8)){finished=true;break;}
            if(std::strncmp(line,"info ",5))continue;
            std::istringstream text(line);std::string token,move,kind;double score=0.;bool have=false;
            while(text>>token){
                if(token=="score"){int v;text>>kind>>v;score=kind=="mate"?(v>0?1.:-1.):std::tanh(v/600.);have=true;}
                else if(token=="pv"){text>>move;break;}
            }
            if(have&&!move.empty())scores[move]=score;
        }
        if(!finished)throw std::runtime_error("engine stopped");
        result.assign(list.size(),0.f);
        for(size_t i=0;i<list.size();i++){
            State child=apply(s,list[i]);
            U king=child.pieces[5]&child.colors[s.turn];
            if(!(child.pieces[5]&child.colors[!s.turn])){result[i]=1.f;continue;}
            if(!king||attacked(child,__builtin_ctzll(king),!s.turn)){result[i]=-1.f;continue;}
            auto found=scores.find(uci(list[i]));
            if(found!=scores.end())result[i]=float(found->second);
        }
        return true;
    }
};
#ifdef FOW_HISTORY_BELIEF
#define CHECK_NET_READY 1
// One connection to net_server.py: the network's score of every legal move of a board (inputs as net_extract.cpp).
struct CheckNet {
    int fd=-1;
    explicit CheckNet(const char* path) {
        fd=socket(AF_UNIX,SOCK_STREAM,0);
        sockaddr_un address{};address.sun_family=AF_UNIX;std::strncpy(address.sun_path,path,sizeof address.sun_path-1);
        if(fd<0||connect(fd,(sockaddr*)&address,sizeof address))throw std::runtime_error("cannot reach the network server");
    }
    ~CheckNet(){if(fd>=0)close(fd);}
    bool put(const uint8_t* data,size_t n){while(n){ssize_t k=::send(fd,data,n,MSG_NOSIGNAL);if(k<=0)return false;data+=k;n-=size_t(k);}return true;}
    bool get(uint8_t* data,size_t n){while(n){ssize_t k=::recv(fd,data,n,0);if(k<=0)return false;data+=k;n-=size_t(k);}return true;}
    // memory: the opponent's last moves on this board's way in (policy::remember); ours: our last four moves, newest
    // first (from | to << 6, -1 unknown); previous_to: where our newest move landed.
    bool scores(const State& s,const std::vector<Move>& list,int previous_to,uint64_t memory,const int* ours,std::vector<float>& result) {
        const bool mover=s.turn;const int flip=mover?0:56;
        const U mine=visible(s,mover),theirs=visible(s,!mover);
        std::vector<uint8_t> out(4+83+3*list.size());
        const uint16_t count=uint16_t(list.size()),ply=uint16_t(std::max(0,std::min(60000,(s.fullmove-1)*2+(s.turn?0:1))));
        std::memcpy(out.data(),&count,2);std::memcpy(out.data()+2,&ply,2);
        uint8_t* b=out.data()+4;
        for(int q=0;q<64;q++){
            const int kind=s.kind(q);
            uint8_t code;
            if(kind<0)code=(mine&bit(q))?19:0;
            else if(s.colors[mover]&bit(q))code=uint8_t(((theirs&bit(q))?20:1)+kind);
            else code=uint8_t(((mine&bit(q))?7:13)+kind);
            b[q^flip]=code;
        }
        b[64]=previous_to>=0&&previous_to<64?uint8_t(previous_to^flip):255;
        b[65]=s.ep>=0?uint8_t(s.ep^flip):255;
        const int home=mover?0:56,away=mover?56:0;
        b[66]=uint8_t(((s.rights>>(home+7))&1)|(((s.rights>>home)&1)<<1)|(((s.rights>>(away+7))&1)<<2)|(((s.rights>>away)&1)<<3));
        std::memset(b+67,255,16);
        const int known=int(memory>>48);
        for(int k=0;k<4;k++){
            if(ours[k]>=0){b[67+4*k]=uint8_t((ours[k]&63)^flip);b[68+4*k]=uint8_t(((ours[k]>>6)&63)^flip);}
            if(k<known){b[69+4*k]=uint8_t((int(memory>>(12*k))&63)^flip);b[70+4*k]=uint8_t((int(memory>>(12*k+6))&63)^flip);}
        }
        uint8_t* m=b+83;
        for(size_t i=0;i<list.size();i++){
            m[3*i]=uint8_t(list[i].from^flip);m[3*i+1]=uint8_t(list[i].to^flip);m[3*i+2]=uint8_t(list[i].promotion<0?0:list[i].promotion);
        }
        result.resize(list.size());
        return put(out.data(),out.size())&&get(reinterpret_cast<uint8_t*>(result.data()),4*list.size());
    }
};
#endif
#endif

// Records of CHECK_DUMP. truth_at: which entry is the true board (-1: not tracked); top and sampled: how many
// entries are the heaviest boards and how many were drawn evenly from the other boards - top; seen: the squares
// the player sees. An entry: the board's share of the belief's weight, how many boards are heavier, and its 64
// squares (0 empty, 1-6 white pawn to king, 7-12 black).
struct DumpHead { char game[16]; int32_t side,ply,boards,entries,truth_at,truth_rank,top,sampled; uint64_t seen; };
struct DumpEntry { float share; int32_t rank; uint8_t board[64]; };

// Chance that a board of weight `mine` is drawn when the `top` heaviest boards are taken for certain and
// `count - top` more are drawn from the rest in proportion to weight (heavy ones among them for certain).
// `sorted` holds all weights, heaviest first.
static double inclusion(const std::vector<float>& sorted,double mine,size_t count,size_t top) {
    const size_t n=sorted.size();
    if(n<=count)return 1.;
    if(top>=count)return mine>=sorted[count-1]?1.:0.;
    if(top&&mine>=sorted[top-1])return 1.;
    double rest=0.;for(size_t i=top;i<n;i++)rest+=sorted[i];
    size_t certain=0;const size_t places=count-top;double tau=rest/double(places);
    while(certain<places-1&&sorted[top+certain]>=tau){rest-=sorted[top+certain];certain++;tau=rest/double(places-certain);}
    return mine>=tau?1.:mine/tau;
}
static const double SHARP_POWERS[]={.25,.5,.7,.85,1.15,1.3,1.5,2.};
int main(int argc,char** argv) {
    if(argc<4){std::fprintf(stderr,"usage: belief_check TABLE KEEP MIX [VERIFY] < events.txt\n");return 2;}
    const bool sharp=std::getenv("CHECK_SHARP")!=nullptr;
    const bool king_report=std::getenv("CHECK_KING")!=nullptr;
    initialize();
    policy::Table table;const bool unweighted=std::string(argv[1])=="plain";
    if(unweighted){}
    else if(std::string(argv[1])=="-")table.weight.assign(policy::TOTAL,0.f);
    else if(!table.load(argv[1])){std::fprintf(stderr,"cannot read %s\n",argv[1]);return 1;}
    const size_t keep=std::stoull(argv[2]);const float mix=std::stof(argv[3]);
    policy::Book book;      // CHECK_BOOK=path adds an opening book (CHECK_BOOK_CAP sets its largest share)
    if(const char* text=std::getenv("CHECK_BOOK")){
        if(!book.load(text)){std::fprintf(stderr,"cannot read book %s\n",text);return 1;}
        if(const char* cap=std::getenv("CHECK_BOOK_CAP"))book.cap=std::stof(cap);
    }
    const bool verify=argc>4&&std::string(argv[4])=="1";
#ifdef FOW_HISTORY_BELIEF
    policy::History history;   // CHECK_HISTORY=path adds the weights for a move's relation to the mover's last four moves
    if(const char* text=std::getenv("CHECK_HISTORY"))if(!history.load(text)){std::fprintf(stderr,"cannot read history weights %s\n",text);return 1;}
    State before;Move ours{};bool have_before=false,have_ours=false;long recalled_right=0,recalled_wrong=0,recalled_none=0;
#endif
    FILE* dump=nullptr;size_t dump_top=192,dump_sample=64;
    if(const char* text=std::getenv("CHECK_DUMP")){dump=std::fopen(text,"wb");if(!dump){std::perror("dump");return 1;}}
    if(const char* text=std::getenv("CHECK_DUMP_TOP"))dump_top=std::stoull(text);
    if(const char* text=std::getenv("CHECK_DUMP_SAMPLE"))dump_sample=std::stoull(text);
    std::unique_ptr<Pool> pool,plain;
    std::string line,game;char side='w';bool dead=true;long checked=0,differ=0;double seconds=0.;
    size_t limit=4000000;
    if(const char* text=std::getenv("CHECK_CAPACITY"))limit=std::stoull(text);
    size_t threads=3;      // CHECK_THREADS=1 makes the update single-threaded, so that two runs give the same output
    if(const char* text=std::getenv("CHECK_THREADS"))threads=std::stoull(text);
#ifdef FOW_ENGINE_BELIEF
    signal(SIGPIPE,SIG_IGN);
    std::vector<std::unique_ptr<CheckEngine>> engines;
    size_t engine_top=2000;double engine_seconds=.8;float engine_terms[4]={1.41f,-3.98f,.01f,.18f};
    uint64_t engine_boards=0;double engine_time=0.;
    if(const char* text=std::getenv("CHECK_ENGINE_TOP"))engine_top=std::stoull(text);
    if(const char* text=std::getenv("CHECK_ENGINE_SECONDS"))engine_seconds=std::stod(text);
    if(const char* text=std::getenv("CHECK_ENGINE_TERMS")){
        std::istringstream parts(text);std::string part;int k=0;
        while(k<4&&std::getline(parts,part,','))engine_terms[k++]=std::stof(part);
    }
    int net_count=0;
#ifdef CHECK_NET_READY
    std::vector<std::unique_ptr<CheckNet>> nets;size_t net_top=2000;
    int ours_past[4]={-1,-1,-1,-1};uint64_t true_memory=0;
    long net_truth=0;double net_truth_table=0.,net_truth_with=0.;
    if(const char* path=std::getenv("CHECK_NET")){
        net_count=16;
        if(const char* text=std::getenv("CHECK_NET_THREADS"))net_count=std::max(1,std::atoi(text));
        if(const char* text=std::getenv("CHECK_NET_TOP"))net_top=std::stoull(text);
        for(int i=0;i<net_count;i++)nets.push_back(std::make_unique<CheckNet>(path));
        if(!history.ready())history.weight.assign(policy::HISTORY,0.f);     // the boards must remember their moves
    }
#endif
    if(const char* path=std::getenv("CHECK_ENGINE")){
        int count=2;
        if(const char* text=std::getenv("CHECK_ENGINE_THREADS"))count=std::max(1,std::atoi(text));
        if(net_count)count=net_count;
        for(int i=0;i<count;i++)engines.push_back(std::make_unique<CheckEngine>(path));
    }
#endif
    while(std::getline(std::cin,line)){
        if(line.size()<2)continue;
        const char kind=line[0];const std::string rest=line.substr(2);
        if(kind=='G'){
            std::istringstream in(rest);in>>game>>side;
#ifdef FOW_ENGINE_BELIEF
            if(pool){engine_boards+=pool->engine_parents;engine_time+=pool->engine_time;}
#endif
            pool=std::make_unique<Pool>(side=='w',limit);
            pool->table=unweighted?nullptr:&table;pool->keep=keep;pool->mix=mix;pool->threads=threads;
            pool->overflow_sample=unweighted?262144:0;seconds=0.;
            if(book.ready()&&!unweighted)pool->book=&book;
#ifdef FOW_HISTORY_BELIEF
            if(history.ready()&&!unweighted)pool->history=&history;
#ifdef FOW_HISTORY_SHARE
            if(const char* text=std::getenv("CHECK_HISTORY_SHARE"))pool->history_share=std::stof(text);
#endif
            have_before=have_ours=false;
#endif
#ifdef CHECK_NET_READY
            for(int k=0;k<4;k++)ours_past[k]=-1;
            true_memory=0;
            if(!nets.empty()&&!unweighted){
                pool->engine_top=net_top;pool->engine_seconds=1e9;
                pool->engine_terms[0]=1.f;pool->engine_terms[1]=pool->engine_terms[2]=pool->engine_terms[3]=0.f;
                Pool* held=pool.get();
                for(size_t k=0;k<nets.size();k++){
                    CheckNet* net=nets[k].get();CheckEngine* engine=engines.empty()?nullptr:engines[k].get();
                    pool->engines.push_back([=,&ours_past](const State& s,const std::vector<Move>& list,std::vector<float>& out){
                        const size_t at=size_t(&s-held->states.data());
                        const uint64_t memory=held->memory.size()==held->states.size()&&at<held->memory.size()?held->memory[at]:0;
                        if(!net->scores(s,list,held->last_to,memory,ours_past,out))return false;
                        if(engine){
                            std::vector<float> v;
                            if(engine->values(s,list,v)&&v.size()==list.size()){
                                float best=-2.f;for(float x:v)best=std::max(best,x);
                                for(size_t i=0;i<v.size();i++)
                                    out[i]+=engine_terms[0]*v[i]+engine_terms[1]*std::min(best-v[i],.3f)
                                           +engine_terms[2]*(v[i]>=best-1e-6f?1.f:0.f)+engine_terms[3]*(v[i]>=best-.03f?1.f:0.f);
                            }
                        }
                        return true;
                    });
                }
            }else
#endif
#ifdef FOW_ENGINE_BELIEF
            if(!engines.empty()&&!unweighted&&engine_top){
                pool->engine_top=engine_top;pool->engine_seconds=engine_seconds;
                for(int k=0;k<4;k++)pool->engine_terms[k]=engine_terms[k];
                for(auto& e:engines){
                    CheckEngine* one=e.get();
                    pool->engines.push_back([one](const State& s,const std::vector<Move>& list,std::vector<float>& out){return one->values(s,list,out);});
                }
            }
#endif
            plain.reset();
            if(verify){plain=std::make_unique<Pool>(side=='w',limit);plain->threads=3;}
            dead=false;continue;
        }
        if(dead||!pool)continue;
        if(kind=='A'){
#ifdef FOW_HISTORY_BELIEF
            try{ours=parse_move(rest);have_ours=have_before;}catch(const std::exception&){have_ours=false;}
#endif
#ifdef CHECK_NET_READY
            for(int k=3;k>0;k--)ours_past[k]=ours_past[k-1];
            try{const Move mine=parse_move(rest);ours_past[0]=int(mine.from)|(int(mine.to)<<6);}catch(const std::exception&){ours_past[0]=-1;}
#endif
            if(fb_move(pool.get(),rest.c_str())){dead=true;std::printf("%s %c -1 0 0 0 0 0 move-error:%s\n",game.c_str(),side,pool->error.c_str());}
            if(plain&&fb_move(plain.get(),rest.c_str()))plain.reset();
        }else if(kind=='O'){
            auto began=Clock::now();int failed=fb_observe(pool.get(),rest.c_str(),0.);
            seconds+=std::chrono::duration<double>(Clock::now()-began).count();
            if(failed){
                dead=true;std::printf("%s %c -1 0 0 0 0 0 lost:%s\n",game.c_str(),side,pool->error.c_str());continue;
            }
            if(plain){
                if(fb_observe(plain.get(),rest.c_str(),0.))plain.reset();
                else if(!pool->trims){
                    checked++;
                    std::unordered_set<State,Hash> a(pool->states.begin(),pool->states.end());
                    bool same=a.size()==plain->states.size();
                    if(same)for(const auto& s:plain->states)if(!a.count(s)){same=false;break;}
                    if(!same){differ++;std::fprintf(stderr,"sets differ: game %s side %c sizes %zu %zu\n",game.c_str(),side,pool->states.size(),plain->states.size());}
                }
            }
        }else if(kind=='R'){
            std::istringstream in(rest);std::string text;int taken=-1;in>>text>>taken;
            const size_t n=pool->states.size();
            if(!n)continue;
            try{
                const Move m=parse_move(text);
                const bool weighted=pool->weights.size()==n;
                const State first=apply(pool->states[0],m);
                const U mine=first.colors[pool->side]&~(first.pieces[0]|first.pieces[5]);
                double by_weight[64]={0.},by_board[64]={0.},all=0.;
                for(size_t i=0;i<n;i++){
                    const State child=apply(pool->states[i],m);const double w=weighted?pool->weights[i]:1./double(n);all+=w;
                    U men=mine;
                    while(men){int q=pop(men);if(attacked(child,q,!pool->side)){by_weight[q]+=w;by_board[q]+=1.;}}
                }
                U men=mine;
                while(men){
                    int q=pop(men);
                    std::printf("R %s %c %d %d %c %d %.5f %.5f %d %zu\n",game.c_str(),side,first.fullmove,q,symbols[first.kind(q)],attacked(first,q,pool->side)?1:0,
                                all>0.?by_weight[q]/all:0.,by_board[q]/double(n),q==taken?1:0,n);
                }
                // The same for every man of ours including pawns, with the ply of the move ("Q"), and the chance that the
                // move leaves our king capturable at once ("K"), for reviews of single games (analysis/arena_review.py).
                {
                    const State& before=pool->states[0];
                    const int ply=(before.fullmove-1)*2+(before.turn?0:1);
                    const U all_men=first.colors[pool->side]&~first.pieces[5];
                    double qw[64]={0.},qb[64]={0.},kw=0.,kb=0.;
                    for(size_t i=0;i<n;i++){
                        const State child=apply(pool->states[i],m);const double w=weighted?pool->weights[i]:1./double(n);
                        U rest_men=all_men;
                        while(rest_men){int q=pop(rest_men);if(attacked(child,q,!pool->side)){qw[q]+=w;qb[q]+=1.;}}
                        U king=child.pieces[5]&child.colors[pool->side];
                        if(!king||attacked(child,__builtin_ctzll(king),!pool->side)){kw+=w;kb+=1.;}
                    }
                    U rest_men=all_men;
                    while(rest_men){
                        int q=pop(rest_men);
                        std::printf("Q %s %c %d %d %c %d %.5f %.5f %d %zu\n",game.c_str(),side,ply,q,symbols[first.kind(q)],attacked(first,q,pool->side)?1:0,
                                    all>0.?qw[q]/all:0.,qb[q]/double(n),q==taken?1:0,n);
                    }
                    std::printf("K %s %c %d %s %.5f %.5f %zu\n",game.c_str(),side,ply,text.c_str(),all>0.?kw/all:0.,kb/double(n),n);
                }
            }catch(const std::exception&){}
        }else if(kind=='T'){
            State truth=from_fen(rest);
            const size_t n=pool->states.size();
            const bool weighted=pool->weights.size()==n;
            double mine=-1.,squares=0.;
            for(size_t i=0;i<n;i++){
                double w=weighted?pool->weights[i]:1./double(n);squares+=w*w;
                const State& s=pool->states[i];
                if(mine<0.&&s.pieces==truth.pieces&&s.colors==truth.colors)mine=w;
            }
            long rank=0;
            if(mine>=0.&&weighted)for(float w:pool->weights)rank+=w>mine;
#ifdef FOW_HISTORY_BELIEF
            // Does the true board remember, as the opponent's newest move, the move that was really played?
            if(pool->history&&have_ours&&mine>=0.&&pool->memory.size()==n){
                const State after=apply(before,ours);int code=-1;
                moves(after,after.turn,[&](Move m){State child=apply(after,m);if(child.pieces==truth.pieces&&child.colors==truth.colors)code=m.from|(m.to<<6);});
                for(size_t i=0;i<n&&code>=0;i++){
                    const State& s=pool->states[i];
                    if(!(s.pieces==truth.pieces&&s.colors==truth.colors))continue;
                    if(!(pool->memory[i]>>48))recalled_none++;
                    else if(int(pool->memory[i]&4095)==code)recalled_right++;
                    else recalled_wrong++;
                    break;
                }
            }
#ifdef CHECK_NET_READY
            // The network on the true path: the real opponent move from the real board, with the real moves before.
            if(have_ours){
                const State after=apply(before,ours);
                std::vector<Move> list;int played=-1;
                moves(after,after.turn,[&](Move m){
                    State child=apply(after,m);
                    if(played<0&&child.pieces==truth.pieces&&child.colors==truth.colors)played=int(list.size());
                    list.push_back(m);
                });
                if(played>=0){
                    if(!nets.empty()&&!unweighted&&list.size()>=2&&list.size()<=256){
                        std::vector<float> extra;
                        if(nets[0]->scores(after,list,ours.to,true_memory,ours_past,extra)){
                            policy::Context context(after,ours.to);
                            std::vector<double> plain(list.size()),with(list.size());
                            double top_plain=-1e30,top_with=-1e30;
                            for(size_t i=0;i<list.size();i++){
                                int f[policy::SLOTS];policy::features(after,context,list[i],f);
                                plain[i]=table.score(f);with[i]=plain[i]+extra[i];
                                top_plain=std::max(top_plain,plain[i]);top_with=std::max(top_with,with[i]);
                            }
                            double sum_plain=0.,sum_with=0.;
                            for(size_t i=0;i<list.size();i++){sum_plain+=std::exp(plain[i]-top_plain);sum_with+=std::exp(with[i]-top_with);}
                            net_truth++;
                            net_truth_table+=plain[played]-top_plain-std::log(sum_plain)+std::log(double(list.size()));
                            net_truth_with+=with[played]-top_with-std::log(sum_with)+std::log(double(list.size()));
                        }
                    }
                    true_memory=policy::remember(true_memory,list[played]);
                }else true_memory=0;
            }
#endif
            before=truth;have_before=true;have_ours=false;
#endif
            int ply=(truth.fullmove-1)*2+(truth.turn?0:1);
            if(dump&&weighted&&n){
                std::vector<uint32_t> order(n);
                for(size_t i=0;i<n;i++)order[i]=uint32_t(i);
                std::sort(order.begin(),order.end(),[&](uint32_t a,uint32_t b){return pool->weights[a]!=pool->weights[b]?pool->weights[a]>pool->weights[b]:a<b;});
                double all=0.;for(float w:pool->weights)all+=w;
                const size_t top=std::min(n,dump_top);
                std::vector<size_t> picks;
                for(size_t k=0;k<top;k++)picks.push_back(k);
                if(n-top<=dump_sample)for(size_t k=top;k<n;k++)picks.push_back(k);
                else{
                    std::mt19937_64 rng(std::hash<std::string>()(game)*1000003ULL+uint64_t(ply)*2+(side=='w'));
                    std::unordered_set<size_t> drawn;
                    while(drawn.size()<dump_sample)drawn.insert(top+size_t(rng()%(n-top)));
                    std::vector<size_t> sorted_draws(drawn.begin(),drawn.end());std::sort(sorted_draws.begin(),sorted_draws.end());
                    for(size_t k:sorted_draws)picks.push_back(k);
                }
                const size_t sampled=picks.size()-top;
                long at=-1;size_t truth_position=n;
                for(size_t k=0;k<n&&mine>=0.;k++){
                    const State& s=pool->states[order[k]];
                    if(s.pieces==truth.pieces&&s.colors==truth.colors){truth_position=k;break;}
                }
                if(truth_position<n){
                    for(size_t e=0;e<picks.size();e++)if(picks[e]==truth_position)at=long(e);
                    if(at<0){at=long(picks.size());picks.push_back(truth_position);}
                }
                DumpHead head{};
                std::strncpy(head.game,game.c_str(),sizeof head.game-1);
                head.side=side=='w';head.ply=ply;head.boards=int32_t(n);head.entries=int32_t(picks.size());head.truth_at=int32_t(at);
                head.truth_rank=truth_position<n?int32_t(truth_position):-1;head.top=int32_t(top);head.sampled=int32_t(sampled);
                head.seen=visible(truth,pool->side);
                std::fwrite(&head,sizeof head,1,dump);
                for(size_t k:picks){
                    const State& s=pool->states[order[k]];
                    DumpEntry entry{};entry.share=float(pool->weights[order[k]]/all);entry.rank=int32_t(k);
                    for(int q=0;q<64;q++){const int p=s.kind(q);entry.board[q]=p<0?0:uint8_t(1+p+((s.colors[1]&bit(q))?0:6));}
                    std::fwrite(&entry,sizeof entry,1,dump);
                }
            }
            double draws[4]={0.,0.,0.,0.};
            if(mine>=0.){
                std::vector<float> sorted=weighted?pool->weights:std::vector<float>(n,1.f/float(n));
                std::sort(sorted.begin(),sorted.end(),std::greater<float>());
                draws[0]=inclusion(sorted,mine,256,0);draws[1]=inclusion(sorted,mine,256,192);
                draws[2]=inclusion(sorted,mine,512,0);draws[3]=inclusion(sorted,mine,512,384);
            }
            double hit_weight=0.,hit_boards=0.,all_weight=0.;
            for(size_t i=0;i<n;i++){
                const State& s=pool->states[i];double w=weighted?pool->weights[i]:1./double(n);all_weight+=w;
                U king=s.pieces[5]&s.colors[pool->side];
                if(king&&attacked(s,__builtin_ctzll(king),!pool->side)){hit_weight+=w;hit_boards+=1.;}
            }
            std::printf("%s %c %d %zu %d %.6g %ld %.6g %.3f %.4f %.4f %.4f %.4f %.5f %.5f",game.c_str(),side,ply,n,mine>=0.?1:0,mine>=0.?mine*double(n):0.,mine>=0.?rank:-1,
                        squares>0.?1./squares:0.,seconds,draws[0],draws[1],draws[2],draws[3],all_weight>0.?hit_weight/all_weight:0.,n?hit_boards/double(n):0.);
            if(sharp&&all_weight>0.){
                // CHECK_SHARP=1: the true board's share, the entropy of the weights, and the sum of the shares to
                // each power in SHARP_POWERS, so that the share after raising every weight to a power can be read.
                double entropy=0.,sums[sizeof(SHARP_POWERS)/sizeof(SHARP_POWERS[0])]={};
                for(size_t i=0;i<n;i++){
                    const double q=(weighted?pool->weights[i]:1./double(n))/all_weight;
                    if(q<=0.)continue;
                    const double l=std::log(q);entropy-=q*l;
                    for(size_t k=0;k<sizeof(SHARP_POWERS)/sizeof(SHARP_POWERS[0]);k++)sums[k]+=std::exp(SHARP_POWERS[k]*l);
                }
                std::printf(" S %.8g %.6g",mine>=0.?mine/all_weight:0.,entropy);
                for(double v:sums)std::printf(" %.8g",v);
            }
            if(king_report&&all_weight>0.){
                // CHECK_KING=1: where the belief puts the opponent's king, against where it stands.
                double by_square[64]={};size_t on_true=0;
                const U real=truth.pieces[5]&truth.colors[!pool->side];
                for(size_t i=0;i<n;i++){
                    const State& s=pool->states[i];const U k=s.pieces[5]&s.colors[!pool->side];
                    if(!k)continue;
                    by_square[__builtin_ctzll(k)]+=(weighted?pool->weights[i]:1./double(n))/all_weight;
                    if(k==real)on_true++;
                }
                int best=0,held=0;double spread=0.;
                for(int q=0;q<64;q++){
                    if(by_square[q]>by_square[best])best=q;
                    if(by_square[q]>0.){held++;spread-=by_square[q]*std::log(by_square[q]);}
                }
                const int at=real?__builtin_ctzll(real):-1;
                std::printf(" K %.6g %.6g %.6g %d %d %.5g %d",at>=0?by_square[at]:0.,double(on_true)/double(n),by_square[best],best==at?1:0,held,spread,at);
                // The whole distribution, for fitting (king_share_report.py --dump): squares with a share above 1e-5.
                std::printf(" KS");
                for(int q=0;q<64;q++)if(by_square[q]>1e-5)std::printf(" %d:%.5g",q,by_square[q]);
            }
            std::printf("\n");
        }
    }
    if(dump)std::fclose(dump);
    std::fprintf(stderr,"plain comparison: %ld updates checked, %ld differ\n",checked,differ);
#ifdef FOW_HISTORY_BELIEF
    std::fprintf(stderr,"history: the true board remembered the opponent's real last move on %ld turns, another move on %ld, none on %ld\n",recalled_right,recalled_wrong,recalled_none);
#endif
#ifdef FOW_ENGINE_BELIEF
    if(pool){engine_boards+=pool->engine_parents;engine_time+=pool->engine_time;}
    std::fprintf(stderr,"engine values: %llu boards in %.1f s\n",(unsigned long long)engine_boards,engine_time);
#endif
#ifdef CHECK_NET_READY
    if(net_truth)std::fprintf(stderr,"network on the true path: %ld opponent moves, nats above an even spread over the legal moves: table %+.3f, table and network %+.3f\n",
                              net_truth,net_truth_table/double(net_truth),net_truth_with/double(net_truth));
#endif
    return differ?3:0;
}
