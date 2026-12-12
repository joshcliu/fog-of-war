// Serialize one complete decision depth using native Fogitos move and sighting rules.
#include "belief.cpp"
#include <fstream>
#include <iostream>
#include <map>
#include <unordered_map>
#include <sys/resource.h>
#include <zlib.h>

class BookWriter {
    gzFile file;
    std::vector<unsigned char> buffer;
    void flush() {
        if (gzwrite(file,buffer.data(),static_cast<unsigned>(buffer.size()))!=int(buffer.size()))
            throw std::runtime_error("book write failed");
        buffer.clear();
    }
public:
    uint64_t raw=0;
    explicit BookWriter(const char* path):file(gzopen(path,"wb6")) {
        if(!file)throw std::runtime_error("cannot open book");
        buffer.reserve(65536);
    }
    void byte(uint8_t v) {buffer.push_back(v);++raw;if(buffer.size()==65536)flush();}
    void integer(uint64_t v) {while(v>=128){byte(uint8_t(v)|128);v>>=7;}byte(uint8_t(v));}
    void text(const std::string& s) {for(unsigned char c:s)byte(c);}
    void finish() {flush();if(gzclose(file)!=Z_OK)throw std::runtime_error("could not finish book");}
};

struct Census {
    bool actor;
    int depth;
    std::unordered_map<std::string,uint32_t> view_ids;
    std::vector<std::string> views;
    std::unordered_map<uint64_t,uint32_t> edge_ids;
    std::vector<uint64_t> edges;
    std::unordered_map<State,uint32_t,Hash> board_ids;
    std::vector<State> boards;
    std::vector<uint64_t> members;
    uint64_t legal_lines=0,entries=0,largest=0;

    uint32_t view_id(const State& b) {
        auto view=observation(b,actor);
        auto insertion=view_ids.emplace(view,views.size());
        if(insertion.second)views.push_back(std::move(view));
        return insertion.first->second;
    }
    uint32_t edge(uint32_t parent,uint32_t token) {
        uint64_t key=(uint64_t(parent)<<32)|token;
        auto insertion=edge_ids.emplace(key,edges.size()+1);
        if(insertion.second)edges.push_back(key);
        return insertion.first->second;
    }
    explicit Census(int d):actor(d%2==0),depth(d){}
    void visit(const State& board,uint32_t history,int level) {
        history=edge(history,view_id(board));
        if(level==depth){
            ++legal_lines;
            auto insertion=board_ids.emplace(board,boards.size());
            if(insertion.second)boards.push_back(board);
            members.push_back((uint64_t(history)<<32)|insertion.first->second);
            return;
        }
        moves(board,board.turn,[&](Move move){
            State child=apply(board,move);
            if(!survived(child,board.turn)||child.halfmove>=100)return;
            bool has_move=false;
            moves(child,child.turn,[&](Move){has_move=true;});
            if(!has_move)return;
            uint32_t parent=history;
            if(board.turn==actor){
                uint32_t token=0x80000000u | uint32_t(move.from | (move.to<<6) | ((move.promotion+1)<<12));
                parent=edge(history,token);
            }
            visit(child,parent,level+1);
        });
    }
    void write(BookWriter& out) {
        std::sort(members.begin(),members.end());
        members.erase(std::unique(members.begin(),members.end()),members.end());
        out.text("FOWB1");out.integer(depth);
        out.integer(views.size());
        for(const auto& view:views)out.text(view);
        out.integer(edges.size());
        for(uint64_t e:edges){out.integer(e>>32);out.integer(uint32_t(e));}
        out.integer(boards.size());
        for(const auto& b:boards){
            uint8_t pieces[32]={};
            for(int sq=0;sq<64;++sq){
                const int k=b.kind(sq);
                if(k>=0)pieces[sq/2]|=uint8_t((1+k+((b.colors[true]&bit(sq))?8:0))<<(4*(sq%2)));
            }
            for(uint8_t value:pieces)out.byte(value);
            out.integer(b.promoted);out.integer(b.rights);out.integer(b.ep+1);
            out.integer(b.turn);out.integer(b.halfmove);out.integer(b.fullmove);
        }
        for(size_t i=0;i<members.size();){
            const auto id=members[i]>>32;
            size_t j=i+1;
            while(j<members.size() && (members[j]>>32)==id)++j;
            ++entries;largest=std::max<uint64_t>(largest,j-i);
            out.integer(id);out.integer(j-i);
            uint32_t last=0;
            while(i<j){uint32_t b=uint32_t(members[i++]);out.integer(b-last);last=b;}
        }
        out.integer(0);
    }
};
int main(int argc,char** argv) {
    if(argc!=3)return 2;
    int d=std::stoi(argv[1]);
    if(d<0||d>5)return 2; // Repetition from the initial board cannot occur three times this early.
    initialize();
    Pool start(true,4000000);
    const auto t=Clock::now();
    Census census(d);
    census.visit(start.states.at(0),0,0);
    BookWriter book(argv[2]);census.write(book);book.finish();
    struct rusage r{};
    if(getrusage(RUSAGE_SELF,&r))return 3;
    std::cout<<census.legal_lines<<' '<<census.entries<<' '<<census.boards.size()<<' '<<census.members.size()
             <<' '<<census.largest<<' '<<census.views.size()<<' '<<census.edges.size()<<' '<<book.raw
             <<' '<<r.ru_maxrss<<' '<<std::chrono::duration<double>(Clock::now()-t).count()<<'\n';
}
