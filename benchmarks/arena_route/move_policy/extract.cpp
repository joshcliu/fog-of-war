// Training rows for the move model: for each position and the move played from it, the features of
// every legal move, which one was played, and which moves the other side could not have told apart
// from it (they leave the other side with the same view).
//
//   extract PREFIX < positions.tsv      (fen <tab> move <tab> square the previous move landed on, or -1)
//
// Writes PREFIX.pos  (int32 x4 per position: input line, legal moves, index of the played move, moves
//                     with the same resulting view as the played one)
//        PREFIX.cand (int32 x(SLOTS+1) per legal move: one table entry per slot, then 1 if same view).
// A position whose played move is not legal is skipped and counted.
#include "belief.cpp"
#include "policy.hpp"
#include <cstdio>
#include <iostream>

int main(int argc,char** argv) {
    if(argc!=2){std::fprintf(stderr,"usage: extract PREFIX < positions.tsv\n");return 2;}
    initialize();
    std::string prefix=argv[1];
    FILE* pos=std::fopen((prefix+".pos").c_str(),"wb");
    FILE* cand=std::fopen((prefix+".cand").c_str(),"wb");
    if(!pos||!cand){std::perror("open");return 1;}
    std::string line;long number=-1,written=0,skipped=0,mismatch=0;
    std::vector<int32_t> rows;
    while(std::getline(std::cin,line)){
        number++;
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos){skipped++;continue;}
        try{
            State s=from_fen(line.substr(0,a));
            Move played=parse_move(line.substr(a+1,b-a-1));
            int previous=std::stoi(line.substr(b+1));
            policy::Context context(s,previous);
            std::vector<Move> list;
            moves(s,s.turn,[&](Move m){list.push_back(m);});
            int index=-1;
            for(size_t i=0;i<list.size();i++)
                if(list[i].from==played.from&&list[i].to==played.to&&list[i].promotion==played.promotion)index=int(i);
            if(index<0||list.size()<2){skipped++;continue;}
            const bool watcher=!s.turn;
            const std::string seen=observation(::apply(s,played),watcher);
            rows.assign(list.size()*(policy::SLOTS+1),0);
            int same=0;
            for(size_t i=0;i<list.size();i++){
                int32_t* row=rows.data()+i*(policy::SLOTS+1);
                int f[policy::SLOTS];
                policy::features(s,context,list[i],f);
                for(int k=0;k<policy::SLOTS;k++)row[k]=f[k];
                State child=::apply(s,list[i]);
                // Check the shortcut that decides when a move can expose the king.
                U king=child.pieces[5]&child.colors[s.turn];
                bool exposed=king&&attacked(child,__builtin_ctzll(king),!s.turn);
                if(exposed!=(f[policy::SLOTS-1]!=0))mismatch++;
                row[policy::SLOTS]=observation(child,watcher)==seen;
                same+=row[policy::SLOTS];
            }
            int32_t head[4]={int32_t(number),int32_t(list.size()),index,same};
            std::fwrite(head,sizeof(int32_t),4,pos);
            std::fwrite(rows.data(),sizeof(int32_t),rows.size(),cand);
            written++;
        }catch(const std::exception&){skipped++;}
    }
    std::fclose(pos);std::fclose(cand);
    std::fprintf(stderr,"positions written %ld, skipped %ld, king-exposure shortcut mismatches %ld, table size %d\n",written,skipped,mismatch,policy::TOTAL);
    return mismatch?3:0;
}
