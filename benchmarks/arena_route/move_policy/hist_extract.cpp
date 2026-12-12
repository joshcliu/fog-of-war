// History category of every legal move, row for row with the .cand file extract.cpp writes: how the move
// relates to the mover's own last two moves. An offline probe of what such features would add to the table.
//
//   hist_extract POSITIONS.tsv META.tsv OUT.hist [wide|shared]
//
// Writes one int32 per legal move of every position extract.cpp keeps (same order):
//   0                      the mover has not moved yet in this game
//   1 + piece + 6*(relation + 5*shuffle)
// piece 0..5 (pawn..king) is the man the move moves. relation: 0 unrelated, 1 takes back the mover's last
// move, 2 moves the same man as the last move elsewhere, 3 takes back the mover's move before last (the man
// has stood still since), 4 moves that man elsewhere. shuffle is 1 when the mover's last move took back the
// move before it. With "wide" the mover's last four moves are used instead:
//   1 + piece + 6*(2*age + back) + 60*shuffle + 180*late
// age 1..4: the man moved is the one the mover moved that many moves ago (0: none of the four); back 1 when the
// move returns it to where it then came from; shuffle 0, 1 (the last move took back the one before) or 2 (and
// that one took back the one before it); late 1 from the mover's move 21 on.
// "shared" writes the same entries through policy::history_entry, the function the worker uses (build against
// a worker from fast58 on); the two files must be identical.
// Also writes OUT.hist.pos (int32 x2 per position: input line, legal moves) to check the rows
// line up with PREFIX.pos.
#include "belief.cpp"
#include <cstdio>
#include <fstream>
#include <iostream>

int main(int argc,char** argv) {
    if(argc!=4&&argc!=5){std::fprintf(stderr,"usage: hist_extract POSITIONS.tsv META.tsv OUT.hist [wide|shared]\n");return 2;}
    const bool wide=argc==5;const bool shared=argc==5&&std::string(argv[4])=="shared";
#ifndef FOW_HISTORY_BELIEF
    if(shared){std::fprintf(stderr,"this worker has no history function\n");return 2;}
#endif
    uint64_t memory[2]={0,0};
    initialize();
    std::ifstream positions(argv[1]),meta(argv[2]);
    FILE* out=std::fopen(argv[3],"wb");
    FILE* check=std::fopen((std::string(argv[3])+".pos").c_str(),"wb");
    if(!out||!check){std::perror("open");return 1;}
    std::string line,info;long number=-1,written=0,skipped=0,game=-1;
    Move last[2][4];int has[2]={0,0};   // each side's last moves, newest first, and how many are known
    std::vector<int32_t> rows;
    while(std::getline(positions,line)&&std::getline(meta,info)){
        number++;
        const long g=std::stol(info.substr(0,info.find('\t')));
        if(g!=game){game=g;has[0]=has[1]=0;memory[0]=memory[1]=0;}
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos){skipped++;continue;}
        bool side=false;Move played{};bool parsed=false;
        try{
            State s=from_fen(line.substr(0,a));
            played=parse_move(line.substr(a+1,b-a-1));
            side=s.turn;parsed=true;
            std::vector<Move> list;
            moves(s,s.turn,[&](Move m){list.push_back(m);});
            int index=-1;
            for(size_t i=0;i<list.size();i++)
                if(list[i].from==played.from&&list[i].to==played.to&&list[i].promotion==played.promotion)index=int(i);
            if(index<0||list.size()<2){skipped++;}
            else{
                const Move* l=last[side];const int known=has[side];
                auto undoes=[&](int a,int b){return known>b&&l[a].from==l[b].to&&l[a].to==l[b].from;};
                const int shuffle=undoes(0,1)?(wide&&undoes(1,2)?2:1):0;
                rows.assign(list.size(),0);
                for(size_t i=0;i<list.size();i++){
                    const Move m=list[i];
                    if(!known)continue;
#ifdef FOW_HISTORY_BELIEF
                    if(shared){rows[i]=policy::history_entry(s,m,memory[side]);continue;}
#endif
                    if(wide){
                        int age=0;
                        for(int k=0;k<known&&k<4;k++)if(m.from==l[k].to){age=k+1;break;}
                        const int back=age&&m.to==l[age-1].from;
                        rows[i]=1+s.kind(m.from)+6*(2*age+back)+60*shuffle+180*(s.fullmove>20);
                    }else{
                        int relation=0;
                        if(m.from==l[0].to)relation=m.to==l[0].from?1:2;
                        else if(known>1&&m.from==l[1].to)relation=m.to==l[1].from?3:4;
                        rows[i]=1+s.kind(m.from)+6*(relation+5*shuffle);
                    }
                }
                int32_t head[2]={int32_t(number),int32_t(list.size())};
                std::fwrite(head,sizeof(int32_t),2,check);
                std::fwrite(rows.data(),sizeof(int32_t),rows.size(),out);
                written++;
            }
        }catch(const std::exception&){skipped++;}
        if(parsed){
            for(int k=3;k>0;k--)last[side][k]=last[side][k-1];last[side][0]=played;has[side]=std::min(4,has[side]+1);
#ifdef FOW_HISTORY_BELIEF
            memory[side]=policy::remember(memory[side],played);
#endif
        }
    }
    std::fclose(out);std::fclose(check);
    std::fprintf(stderr,"positions written %ld, skipped %ld\n",written,skipped);
    return 0;
}
