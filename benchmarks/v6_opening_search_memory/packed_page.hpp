#pragma once
#include "reply_page.hpp"
#include <cstring>
namespace opening_memory::packed {
constexpr uint32_t format=0x31475046; // FPG1 in little-endian order.
constexpr size_t max_histories=4*node_limit;
inline void supported_host(){
    const uint16_t one=1;
    require(*reinterpret_cast<const unsigned char*>(&one)==1 &&
            sizeof(double)==8 && std::numeric_limits<double>::is_iec559,"unsupported archive host");
}
inline uint64_t checksum(const char* data,size_t n){
    uint64_t hash=14695981039346656037ULL;
    for(size_t i=0;i<n;++i) hash=(hash^static_cast<unsigned char>(data[i]))*1099511628211ULL;
    return hash;
}
struct Output {
    std::vector<char> data;
    template<class T> void put(T value) {
        static_assert(std::is_arithmetic_v<T>);
        const char* p=reinterpret_cast<const char*>(&value);data.insert(data.end(),p,p+sizeof(T));
    }
    void text(const std::string& s) {
        require(s.size()<=256,"opening event length");put<uint16_t>(s.size());data.insert(data.end(),s.begin(),s.end());
    }
    void finish(const std::string& path){
        supported_host();
        require(data.size()+8<=byte_limit,"packed page too large");
        put(checksum(data.data(),data.size()));
        std::ofstream out(path,std::ios::binary);out.write(data.data(),data.size());require(bool(out),"packed write");
    }
};
struct Input {
    std::vector<char> bytes;
    size_t at=0;
    explicit Input(const std::string& path){
        supported_host();
        std::ifstream in(path,std::ios::binary|std::ios::ate);
        require(bool(in) && in.tellg()>=12 && in.tellg()<=std::streamoff(byte_limit),"packed page size");
        bytes.resize(size_t(in.tellg())-8);in.seekg(0);in.read(bytes.data(),bytes.size());
        uint64_t expected;in.read(reinterpret_cast<char*>(&expected),sizeof(expected));
        require(bool(in) && checksum(bytes.data(),bytes.size())==expected,"packed page checksum");
    }
    template<class T> T get(){
        static_assert(std::is_arithmetic_v<T>);
        require(sizeof(T)<=bytes.size()-at,"packed page truncated");
        T v;std::memcpy(&v,bytes.data()+at,sizeof(T));at+=sizeof(T);return v;
    }
    std::string text(){
        size_t n=get<uint16_t>();require(n<=256 && n<=bytes.size()-at,"packed string length");
        std::string v(bytes.data()+at,n);at+=n;return v;
    }
};
inline Hist private_history(Recall& recall,const PrivateReply& key,const State& initial) {
    Hist h=recall.append(0,"o:"+observation(initial,true));
    h=recall.append(h,"a:"+key.move);h=recall.append(h,"o:"+key.own_view);
    return recall.append(h,"o:"+key.reply_view);
}
struct Decoder {
    Search& search;
    Input& in;
    double deadline;
    std::vector<Hist> history{0};
    std::vector<std::shared_ptr<Info>> infos;
    size_t nodes=0;
    Hist hist(){auto id=in.get<uint32_t>();require(id<history.size(),"packed history reference");return history[id];}
    void dictionary(){
        uint32_t strings=in.get<uint32_t>();require(strings<=max_histories,"packed event count");
        std::vector<std::string> events;events.reserve(strings);
        for(uint32_t i=0;i<strings;++i){if(!(i%256))check_time(deadline);events.push_back(in.text());}
        uint32_t count=in.get<uint32_t>();require(count<=max_histories,"packed history count");
        history.reserve(size_t(count)+1);
        for(uint32_t i=0;i<count;++i){
            if(!(i%128))check_time(deadline);
            auto parent=hist();auto event=in.get<uint32_t>();require(event<strings,"packed event reference");
            history.push_back(search.recall.append(parent,events[event]));
        }
    }
    NodePtr node(const State& board,const std::shared_ptr<const Trail>& parent,int depth){
        require(++nodes<=node_limit && depth<129,"packed tree bounds");
        if(!(nodes%64))check_time(deadline);
        auto n=std::make_shared<Node>();n->board=board;n->histories={hist(),hist()};
        n->trail=std::make_shared<Trail>(Trail{board,parent,parent->depth+1});
        n->value=in.get<double>();auto flags=in.get<uint8_t>();require(flags<4 && std::isfinite(n->value),"packed node flags");
        n->fresh=flags&1;n->terminal=flags&2;
        auto count=in.get<uint16_t>();if(!count)return n;
        require(count<=256 && !n->terminal,"packed action count");
        auto id=in.get<uint32_t>();Identity identity{board.turn,n->histories[board.turn]};
        if(id==infos.size()){
            std::vector<Move> moves;moves.reserve(count);
            for(size_t i=0;i<count;++i){
                int from=in.get<uint8_t>(),to=in.get<uint8_t>(),promotion=in.get<int8_t>();
                require(from<64 && to<64 && promotion>=-1 && promotion<=4,"packed move");moves.push_back({from,to,promotion});
            }
            auto info=std::make_shared<Info>(identity,std::move(moves));
            info->visits=in.get<uint64_t>();info->rm.updates=in.get<uint64_t>();
            for(auto v:statistics(*info))for(double& x:*v){x=in.get<double>();require(std::isfinite(x),"packed statistic");}
            require(search.infos.emplace(identity,info).second,"split packed information set");infos.push_back(info);
        }
        require(id<infos.size() && infos[id]->identity==identity && infos[id]->actions.size()==count,"packed information set");
        n->info=infos[id];n->children.reserve(count);
        for(auto m:n->info->actions)n->children.push_back(node(::apply(board,m),n->trail,depth+1));
        return n;
    }
};
inline Page load(Search& search,const PrivateReply& key,Hist actual,const std::string& path,double deadline){
    Input in(path);check_time(deadline);
    require(in.get<uint32_t>()==format && in.text()==key.move && in.text()==key.own_view && in.text()==key.reply_view,
            "packed private reply mismatch");
    State initial=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    require(private_history(search.recall,key,initial)==actual,"packed active history");
    Decoder reader{search,in,deadline,{0},{}};reader.dictionary();
    Page page{{},in.get<double>(),0};
    auto root_count=in.get<uint32_t>();require(root_count<=400,"packed root count");
    auto start=std::make_shared<Trail>(Trail{initial,{},0});page.roots.reserve(root_count);
    for(size_t i=0;i<root_count;++i){
        auto first=parse_move(in.text()),reply=parse_move(in.text());
        auto after=::apply(initial,first);auto parent=std::make_shared<Trail>(Trail{after,start,1});
        double counter=in.get<double>(),opponent=in.get<double>(),gift=in.get<double>(),alt=in.get<double>();
        Root r(reader.node(::apply(after,reply),parent,0));r.counter_reach=counter;r.opponent_reach=opponent;
        r.gift=gift;r.alternate=alt;page.roots.push_back(std::move(r));
    }
    require(in.at==in.bytes.size(),"trailing packed page data");check_time(deadline);page.nodes=reader.nodes;
    return page;
}
} // namespace opening_memory::packed
