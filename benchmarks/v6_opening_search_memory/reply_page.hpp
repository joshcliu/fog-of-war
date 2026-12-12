// Compile the exact output of native harvest for one private White reply view.
// Off-path roots that share a possible opponent information set stay in the file.
#pragma once
#include "carry.hpp"
namespace opening_memory {
struct PrivateReply {
    std::string move, own_view, reply_view;
};
struct Step {
    State board;
    std::array<Hist,2> histories;
    std::shared_ptr<const Trail> trail;
};
inline std::array<Hist,2> next_hist(Recall& recall,const Step& from,Move move,const State& to) {
    auto h=from.histories;
    h[from.board.turn]=recall.append(h[from.board.turn],"a:"+uci(move));
    for(bool side:{false,true}) h[side]=recall.append(h[side],"o:"+observation(to,side));
    return h;
}
inline Step advance(Recall& recall,const Step& from,const std::string& text) {
    auto legal=actions(from.board);
    auto it=std::find_if(legal.begin(),legal.end(),[&](Move m){return uci(m)==text;});
    require(it!=legal.end(),"invalid opening path");
    auto board=::apply(from.board,*it);
    return {board,next_hist(recall,from,*it,board),
            std::make_shared<Trail>(Trail{board,from.trail,from.trail->depth+1})};
}
inline size_t write_page(const Search& s,const std::vector<Root>& roots,const PrivateReply& transcript,
                         std::ostream& out) {
    auto initial=s.roots.at(0).node;
    std::map<const Node*,std::pair<std::string,std::string>> paths;
    for(size_t i=0;i<initial->children.size();i++){
        const auto& child=initial->children[i];
        for(size_t j=0;j<child->children.size();j++)
            paths.emplace(child->children[j].get(),std::make_pair(uci(initial->info->actions[i]),uci(child->info->actions[j])));
    }
    out<<std::setprecision(17)<<"FOW_WHITE_REPLY_V1 "<<transcript.move<<' '<<transcript.own_view<<' '
       <<transcript.reply_view<<' '<<s.previous_value<<' '<<roots.size()<<'\n';
    Writer writer{out,{}};
    for(const auto& r:roots){
        const auto& path=paths.at(r.node.get());
        out<<path.first<<' '<<path.second<<' '<<r.counter_reach<<' '<<r.opponent_reach<<' '
           <<r.gift<<' '<<r.alternate.value()<<'\n';
        writer.node(r.node);
    }
    require(bool(out),"write reply page");
    return writer.nodes;
}
struct Page {
    std::vector<Root> roots;
    double previous;
    size_t nodes;
};
inline Page read_page(Search& staged,const PrivateReply& key,Hist actual,
                      const std::string& path,double deadline) {
    std::ifstream in(path,std::ios::binary|std::ios::ate);
    require(bool(in) && in.tellg()>0 && in.tellg()<=std::streamoff(byte_limit),"reply page size");
    in.seekg(0);
    require(read<std::string>(in)=="FOW_WHITE_REPLY_V1" && read<std::string>(in)==key.move &&
            read<std::string>(in)==key.own_view && read<std::string>(in)==key.reply_view,"reply page key");
    double previous=scalar(in);
    auto n=read<size_t>(in);
    require(n<=400,"oversized opening root list");
    auto& recall=staged.recall;
    State initial=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    Hist white=recall.append(0,"o:"+observation(initial,true));
    Hist real=recall.append(white,"a:"+key.move);
    real=recall.append(real,"o:"+key.own_view);real=recall.append(real,"o:"+key.reply_view);
    require(real==actual,"active private history mismatch");
    Step first{initial,{recall.append(0,"fresh:1:"+to_fen(initial)),white},
               std::make_shared<Trail>(Trail{initial,{},0})};
    Reader reader{staged,in,deadline,{}};
    std::map<std::string,Step> first_moves;
    Page page{{},previous,0};
    for(size_t i=0;i<n;i++){
        auto own=read<std::string>(in),reply=read<std::string>(in);
        auto it=first_moves.find(own);
        if(it==first_moves.end()) it=first_moves.emplace(own,advance(recall,first,own)).first;
        Step endpoint=advance(recall,it->second,reply);
        auto counter=scalar(in),opponent=scalar(in),gift=scalar(in),alt=scalar(in);
        Root r(reader.node(endpoint.board,endpoint.histories,it->second.trail));
        r.counter_reach=counter;r.opponent_reach=opponent;r.gift=gift;r.alternate=alt;
        page.roots.push_back(std::move(r));
    }
    std::string extra;
    require(!(in>>extra) && in.eof(),"trailing reply page");
    check_time(deadline);
    page.nodes=reader.nodes;
    return page;
}
}
