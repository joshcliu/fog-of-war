// Positions of saved games with the engine's leaf value, for fitting a fog value (fog_value/fit.py).
// stdin: "GAME idx" then "move whiteview blackview" a ply; stdout: 124-byte records (see fog_value/extract.py).
#include "belief.cpp"
#include "runtime.hpp"
#pragma pack(push,1)
struct Rec{int32_t game;uint16_t ply;uint8_t turn,castle;float sf;int8_t board[64];uint64_t vis[2],king_att[2],att[2];};
#pragma pack(pop)
static uint64_t seen_by(const State& s,bool side){uint64_t out=0;for(int q=0;q<64;q++)if(obscuro::fog_attackers(s,q,side))out|=1ull<<q;return out;}
int main(int argc,char** argv){
    ::initialize();setenv("FOW_EVAL_COMMAND","evalmoves",1);
    obscuro::Evaluator engine(argv[1]);std::string word,white,black;int game=0,ply=0;State world;bool skip=false;long bad=0,failed=0;
    while(std::cin>>word){
        if(word=="GAME"){std::cin>>game;world=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");ply=0;skip=false;continue;}
        std::cin>>white>>black;if(skip)continue;
        if(observation(world,true)!=white||observation(world,false)!=black){skip=true;bad++;continue;}
        bool ok=false;Move sel{};moves(world,world.turn,[&](Move m){if(uci(m)==word){sel=m;ok=true;}});
        if(!ok){skip=true;bad++;continue;}
        State child=::apply(world,sel);ply++;
        if(ply>=6&&!obscuro::terminal(world)&&!obscuro::terminal(child)&&__builtin_popcountll(child.pieces[5])==2){
            try{
                Rec r;std::memset(&r,0,sizeof r);r.game=game;r.ply=ply;r.turn=child.turn;
                r.sf=float(engine.children(world,{sel},{child})[0]);
                for(int p=0;p<6;p++)for(int side=0;side<2;side++){uint64_t b=child.pieces[p]&child.colors[side];while(b){int q=__builtin_ctzll(b);b&=b-1;r.board[q]=side?p+1:-(p+1);}}
                for(int side=0;side<2;side++){
                    r.vis[side]=::visible(child,bool(side));r.att[side]=seen_by(child,bool(side));
                    r.king_att[side]=obscuro::fog_attackers(child,__builtin_ctzll(child.pieces[5]&child.colors[side]),!side);
                }
                std::fwrite(&r,sizeof r,1,stdout);
            }catch(const std::exception& e){failed++;}
        }
        world=child;
    }
    std::cerr<<"bad games "<<bad<<" failed evals "<<failed<<"\n";
}
