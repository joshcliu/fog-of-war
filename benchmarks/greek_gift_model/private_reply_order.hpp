// Inputs are restricted to the simulated mover's visible squares and legal actions.
enum class ReplyOrder { native, captures, learned };
inline ReplyOrder reply_order_mode() {
    const char* mode=std::getenv("FOGITOS_REPLY_EXPANSION");
    if(!mode || std::string(mode)=="off")return ReplyOrder::native;
    if(std::string(mode)=="capture")return ReplyOrder::captures;
    if(std::string(mode)=="learned")return ReplyOrder::learned;
    throw std::runtime_error("unknown reply expansion mode");
}
inline Vec private_reply_scores(ReplyOrder mode,const std::string& view,bool white,const std::vector<Move>& moves) {
    if(mode==ReplyOrder::learned)return policy(view,white,moves,reply_logits,reply_context);
    const int flip=white?0:56;
    Vec odds;std::vector<bool> capture;
    for(auto move:moves){
        odds.push_back(std::exp(reply_logits[(move.from^flip)+64*(move.to^flip)]));
        capture.push_back(std::isalpha(static_cast<unsigned char>(view.at(move.to))) ||
            (std::tolower(static_cast<unsigned char>(view.at(move.from)))=='p' && move.from%8!=move.to%8));
    }
    double total=std::accumulate(odds.begin(),odds.end(),0.),captured=0.;
    for(size_t i=0;i<odds.size();++i){
        odds[i]=.95*odds[i]/total+.05/odds.size();
        if(capture[i])captured+=odds[i];
    }
    if(captured>0.)for(size_t i=0;i<odds.size();++i)odds[i]=.5*(odds[i]+(capture[i]?odds[i]/captured:0.));
    return odds;
}
inline Vec four_replies(const Vec& probabilities,const std::vector<Move>& menu){
    std::vector<size_t> rank(menu.size());
    std::iota(rank.begin(),rank.end(),0);
    size_t n=std::min(size_t(4),rank.size());
    std::partial_sort(rank.begin(),rank.begin()+n,rank.end(),[&](size_t a,size_t b){
        if(probabilities[a]!=probabilities[b])return probabilities[a]>probabilities[b];
        return uci(menu[a])<uci(menu[b]);
    });
    Vec kept(menu.size());
    for(size_t i=0;i<n;++i)kept[rank[i]]=probabilities[rank[i]];
    return normalized(std::move(kept));
}
