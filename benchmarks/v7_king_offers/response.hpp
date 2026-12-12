// Included after the submitted engine and the frozen response table.
namespace king_offer {
using namespace obscuro;

struct Cue {
    int king, target, key;
    int category(Move m) const {
        if(m.to!=target) return 2;
        return m.from==king?0:1;
    }
};

inline std::optional<Cue> offer(const State& before,const State& after,const std::vector<Move>& legal) {
    const bool defender=after.turn;
    const U royals=after.colors[defender]&after.pieces[5];
    if(!royals) return {};
    const int king=__builtin_ctzll(royals);
    // Every neighbor of the stationary defender king is visible in both views.
    U neighbors=kings[king]&after.colors[!defender]&~after.pieces[5];
    int target=-1,kind=-1;
    while(neighbors) {
        int sq=pop(neighbors),piece=after.kind(sq);
        if(before.colors[!defender]&before.pieces[piece]&bit(sq)) continue;
        if(target>=0) return {};
        target=sq;kind=piece;
    }
    if(target<0) return {};
    const U sight=visible(after,defender);
    const U known=after.colors[!defender]&sight&~bit(target);
    const U occupied=(after.occupied()|~sight)&~bit(king)&~bit(target);
    const U guards=(pawns[defender][target]&after.pieces[0]) |
        (knights[target]&after.pieces[1]) | (kings[target]&after.pieces[5]) |
        (slides(target,occupied,true,false)&(after.pieces[2]|after.pieces[4])) |
        (slides(target,occupied,false,true)&(after.pieces[3]|after.pieces[4]));
    const bool visible_guard=(known&guards)!=0;
    const bool took_piece=(before.colors[defender]&bit(target))!=0;
    Cue cue{king,target,0};
    int mask=0;
    for(auto m:legal) mask|=1<<cue.category(m);
    if(!(mask&1)) throw std::logic_error("Missing king capture on offer");
    cue.key=((mask*5+kind)*2+int(visible_guard))*2+int(took_piece);
    return cue;
}

inline Vec distribution(const Cue& cue,const std::vector<Move>& legal,const Vec& native) {
    std::array<double,3> mass{};
    std::array<size_t,3> size{};
    for(size_t i=0;i<legal.size();++i) {
        int c=cue.category(legal[i]);
        mass[c]+=native.at(i);size[c]++;
    }
    Vec mixed(native);
    for(size_t i=0;i<legal.size();++i) {
        int c=cue.category(legal[i]);
        const double conditional=mass[c]>0.?native[i]/mass[c]:1./size[c];
        mixed[i]=.5*native[i]+.5*offer_table[cue.key][c]*conditional;
    }
    return mixed;
}

struct Price { double lift=0.,mass=0.,loss=0.,win=0.; };

inline Price price(const WeightedRoots& roots,size_t action,double deadline) {
    Price p;
    uint64_t visits=0;
    for(const auto& [root,w]:roots) {
        check_time(deadline);
        const auto& child=root->children.at(action);
        if(child->terminal) {
            if(child->value<0.) p.loss+=w;
            if(child->value>0.) p.win+=w;
            continue;
        }
        if(!child->info || child->children.empty()) continue;
        const auto& info=*child->info;
        if(info.identity!=Identity{child->board.turn,child->histories[child->board.turn]})
            throw std::logic_error("Wrong defending history");
        const auto cue=offer(root->board,child->board,info.actions);
        if(!cue) continue;
        const auto& native=info.rm.strategy;
        const auto mixed=distribution(*cue,info.actions,native);
        p.mass+=w;
        for(size_t i=0;i<mixed.size();++i) {
            const double difference=mixed[i]-native[i];
            if(std::abs(difference)>1e-12)
                p.lift+=w*difference*value_visit(child->children.at(i),deadline,visits);
        }
    }
    return p;
}

inline Move choose(Agent& bot,Move native,double deadline,Metrics& metrics) {
    const double started=now();
    try {
        auto roots=committed_defender::support(bot);
        if(roots.empty()){metrics.text("offerStatus","no weighted roots");return native;}
        auto& info=*bot.search->actual;
        const size_t base=committed_defender::index_of(info,uci(native));
        std::vector<Price> prices;
        for(size_t i=0;i<info.actions.size();++i) prices.push_back(price(roots,i,deadline));
        size_t best=base;
        double gain=0.,covered=0.;
        for(size_t i=0;i<prices.size();++i) {
            covered=std::max(covered,prices[i].mass);
            if(prices[base].win>=1.-1e-9 || prices[i].loss>prices[base].loss+1e-9) continue;
            const double premium=prices[i].lift-prices[base].lift-
                std::max(0.,info.utilities[base]-info.utilities[i]);
            if(premium>gain+1e-9){gain=premium;best=i;}
        }
        check_time(deadline);
        metrics.text("offerStatus","complete");metrics.text("offerNative",uci(native));
        metrics.set("offerGain",gain);metrics.set("offerMaxMass",covered);
        metrics.set("offerSelectedMass",prices[best].mass);metrics.set("offerSeconds",now()-started);
        return info.actions[best];
    } catch(const Deadline&) {
        metrics.text("offerStatus","expired");metrics.set("offerSeconds",now()-started);
        return native;
    }
}
}
