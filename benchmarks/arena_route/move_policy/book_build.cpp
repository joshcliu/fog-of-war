// Opening book for the move model: counts of the move played from each view the mover had.
//
//   book_build POSITIONS.tsv META.tsv OUT.book [SKIP_EVERY] [LAST_MOVE] [MIN_TOTAL] [EXCLUDE.txt] [WITHOUT_BOT]
//
// POSITIONS.tsv and META.tsv are the paired files written by prepare_data.py. Games whose number is a
// multiple of SKIP_EVERY are left out (default 0 = none; 7 leaves out the games train.py holds out).
// Views are collected up to the mover's move LAST_MOVE (default 14) and kept if seen MIN_TOTAL times (default 3).
// EXCLUDE.txt lists further game numbers to leave out (the games that replay test sets were cut from; "-" for none).
// WITHOUT_BOT leaves out every move made by the bot of that name.
#include "belief.cpp"
#include <fstream>
#include <iostream>
#include <map>

int main(int argc,char** argv) {
    if(argc<4){std::fprintf(stderr,"usage: book_build POSITIONS.tsv META.tsv OUT.book [SKIP_EVERY] [LAST_MOVE] [MIN_TOTAL]\n");return 2;}
    initialize();
    const long skip=argc>4?std::stol(argv[4]):0;const int last=argc>5?std::stoi(argv[5]):14;const uint32_t least=argc>6?std::stoul(argv[6]):3;
    std::ifstream positions(argv[1]),meta(argv[2]);
    std::unordered_set<long> excluded;
    if(argc>7&&std::string(argv[7])!="-"){std::ifstream list(argv[7]);long g;while(list>>g)excluded.insert(g);}
    const std::string without=argc>8?argv[8]:"";
    std::unordered_map<U,std::map<uint32_t,uint32_t>> counts;
    std::string line,info;long used=0,bad=0;
    while(std::getline(positions,line)&&std::getline(meta,info)){
        const long game=std::stol(info.substr(0,info.find('\t')));
        if((skip&&game%skip==0)||excluded.count(game))continue;
        if(!without.empty()){
            size_t a=info.find('\t'),b=info.find('\t',a+1),e=info.find('\t',b+1);
            if(b!=std::string::npos&&info.substr(b+1,e-b-1)==without)continue;
        }
        size_t a=line.find('\t'),b=line.find('\t',a+1);
        if(a==std::string::npos||b==std::string::npos){bad++;continue;}
        try{
            State s=from_fen(line.substr(0,a));
            if(s.fullmove>last)continue;
            counts[policy::view_key(s,s.turn)][policy::move_code(parse_move(line.substr(a+1,b-a-1)))]++;used++;
        }catch(const std::exception&){bad++;}
    }
    FILE* out=std::fopen(argv[3],"wb");
    if(!out){std::perror("open");return 1;}
    uint64_t kept=0;
    for(auto& view:counts){uint32_t total=0;for(auto& m:view.second)total+=m.second;if(total>=least)kept++;}
    std::fwrite(&kept,8,1,out);
    for(auto& view:counts){
        uint32_t total=0;for(auto& m:view.second)total+=m.second;
        if(total<least)continue;
        uint32_t head[2]={total,uint32_t(view.second.size())};
        std::fwrite(&view.first,8,1,out);std::fwrite(head,4,2,out);
        for(auto& m:view.second){uint32_t pair[2]={m.first,m.second};std::fwrite(pair,4,2,out);}
    }
    std::fclose(out);
    std::fprintf(stderr,"moves used %ld, unreadable %ld, views seen %zu, views kept %llu\n",used,bad,counts.size(),(unsigned long long)kept);
    return 0;
}
