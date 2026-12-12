// Inputs for a network that predicts the opponent's move, row for row with extract.cpp's files.
//
//   net_extract PREFIX < positions.tsv      (the lines extract.cpp read)
//
// Writes PREFIX.net.board  72 bytes per kept position (same positions, same order as PREFIX.pos)
//        PREFIX.net.move    3 bytes per legal move (same moves, same order as PREFIX.cand)
// Everything is from the mover's side: with Black to move the board is turned over (rank 8 becomes rank 1) and
// the colours are swapped, so the mover always plays up the board.
// Board bytes 0-63, one per square (a1 = 0):
//   0       empty, the mover does not see the square      19      empty, the mover sees it
//   1-6     the mover's pawn..king, not seen by the other side      20-25   the same, seen by the other side
//   7-12    the other side's pawn..king that the mover sees         13-18   the same, not seen by the mover
// byte 64 square the previous move landed on (255 none), 65 en-passant square (255 none),
// byte 66 castling rights (1 mover king side, 2 mover queen side, 4 other king side, 8 other queen side), 67-71 zero.
// Move bytes: from, to, promotion (0 none, else piece kind 1 knight .. 4 queen).
#include "belief.cpp"
#include <cstdio>
#include <iostream>

int main(int argc,char** argv) {
    if(argc!=2){std::fprintf(stderr,"usage: net_extract PREFIX < positions.tsv\n");return 2;}
    initialize();
    const std::string prefix=argv[1];
    FILE* board=std::fopen((prefix+".net.board").c_str(),"wb");
    FILE* move=std::fopen((prefix+".net.move").c_str(),"wb");
    if(!board||!move){std::perror("open");return 1;}
    std::string line;long written=0,skipped=0,total=0;
    std::vector<uint8_t> rows;
    while(std::getline(std::cin,line)){
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos){skipped++;continue;}
        try{
            State s=from_fen(line.substr(0,a));
            Move played=parse_move(line.substr(a+1,b-a-1));
            int previous=std::stoi(line.substr(b+1));
            std::vector<Move> list;
            moves(s,s.turn,[&](Move m){list.push_back(m);});
            int index=-1;
            for(size_t i=0;i<list.size();i++)
                if(list[i].from==played.from&&list[i].to==played.to&&list[i].promotion==played.promotion)index=int(i);
            if(index<0||list.size()<2){skipped++;continue;}
            const bool mover=s.turn;
            const int flip=mover?0:56;
            const U mine=visible(s,mover),theirs=visible(s,!mover);
            uint8_t out[72]={0};
            for(int q=0;q<64;q++){
                const int kind=s.kind(q);
                uint8_t code;
                if(kind<0)code=(mine&bit(q))?19:0;
                else if(s.colors[mover]&bit(q))code=uint8_t(((theirs&bit(q))?20:1)+kind);
                else code=uint8_t(((mine&bit(q))?7:13)+kind);
                out[q^flip]=code;
            }
            out[64]=previous>=0&&previous<64?uint8_t(previous^flip):255;
            out[65]=s.ep>=0?uint8_t(s.ep^flip):255;
            const int home=mover?0:56,away=mover?56:0;
            out[66]=uint8_t(((s.rights>>(home+7))&1)|(((s.rights>>home)&1)<<1)|(((s.rights>>(away+7))&1)<<2)|(((s.rights>>away)&1)<<3));
            std::fwrite(out,1,72,board);
            rows.resize(list.size()*3);
            for(size_t i=0;i<list.size();i++){
                rows[3*i]=uint8_t(list[i].from^flip);rows[3*i+1]=uint8_t(list[i].to^flip);
                rows[3*i+2]=uint8_t(list[i].promotion<0?0:list[i].promotion);
            }
            std::fwrite(rows.data(),1,rows.size(),move);
            written++;total+=long(list.size());
        }catch(const std::exception&){skipped++;}
    }
    std::fclose(board);std::fclose(move);
    std::fprintf(stderr,"positions written %ld, skipped %ld, legal moves %ld\n",written,skipped,total);
    return 0;
}
