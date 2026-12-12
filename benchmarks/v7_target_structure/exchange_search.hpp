// Exact material comparison on a small current private belief, after a zeroing move.
namespace exchange_search {
using namespace obscuro;
using Policy = std::map<std::string, Move>;
constexpr int win = 1000;

inline int gain(const State& b, Move m) {
    static constexpr int values[] = {1,3,3,5,9,0};
    int captured = b.kind(m.to);
    if (captured < 0 && b.kind(m.from)==0 && m.to==b.ep && m.from%8!=m.to%8) captured=0;
    return (captured<0 ? 0 : values[captured]) + (m.promotion<0 ? 0 : values[m.promotion]-1);
}

inline std::optional<int> ended(const State& b, bool actor) {
    // Called only up to three plies after a pawn move or capture, so no threefold draw is possible.
    auto value=terminal(b);
    if (value) return int(*value)*(actor?win:-win);
    return {};
}

struct Branch { size_t world; std::vector<int> values; };
struct InformationSet { std::vector<Move> menu; std::vector<Branch> branches; };
struct Result { std::vector<int> floors; Policy policy; };

inline Result evaluate(const std::vector<State>& boards, Move setup, double deadline) {
    Result result{std::vector<int>(boards.size(),win),{}};
    std::map<std::string,InformationSet> groups;
    for (size_t w=0; w<boards.size(); ++w) {
        check_time(deadline);
        const auto& root=boards[w];
        const bool actor=root.turn;
        auto child=apply(root,setup);
        if (auto v=ended(child,actor)) {result.floors[w]=*v; continue;}
        const auto sight=observation(child,actor);
        const int initial=gain(root,setup);
        moves(child,child.turn,[&](Move reply) {
            check_time(deadline);
            auto b=apply(child,reply);
            if (auto v=ended(b,actor)) {result.floors[w]=std::min(result.floors[w],*v); return;}
            auto& group=groups[sight+observation(b,actor)];
            // Equal private sights imply identical legal menus in the arena. Keep canonical UCI order.
            auto menu=actions(b);
            if (group.menu.empty()) group.menu=menu;
            if (group.menu.size()!=menu.size()) throw std::logic_error("exchange legal menu length");
            Branch branch{w,{}};
            const int net=initial-gain(child,reply);
            for (size_t j=0;j<menu.size();++j) {
                const auto m=menu[j], expected=group.menu[j];
                if (m.from!=expected.from || m.to!=expected.to || m.promotion!=expected.promotion)
                    throw std::logic_error("exchange private menu");
                const State leaf=apply(b,m);
                if (auto v=ended(leaf,actor)) branch.values.push_back(*v);
                else {
                    int debit=0;
                    moves(leaf,leaf.turn,[&](Move response){debit=std::max(debit,gain(leaf,response));});
                    branch.values.push_back(net+gain(b,m)-debit);
                }
            }
            group.branches.push_back(std::move(branch));
        });
    }
    for (const auto& [sights,group]:groups) {
        check_time(deadline);
        std::vector<int> best;
        size_t choice=0;
        for (size_t i=0;i<group.menu.size();++i) {
            std::vector<int> scores;
            for (const auto& b:group.branches) scores.push_back(b.values[i]);
            std::sort(scores.begin(),scores.end());
            if (i==0 || scores>best) {best=std::move(scores);choice=i;}
        }
        result.policy.emplace(sights,group.menu[choice]);
        for (const auto& b:group.branches)
            result.floors[b.world]=std::min(result.floors[b.world],b.values[choice]);
    }
    check_time(deadline);
    return result;
}

struct Pending {
    std::string setup;
    size_t next=0;
    Policy policy;
    std::optional<Move> consume(size_t seq,const std::string& actual,const std::vector<std::string>& views,
                                const std::vector<Move>& menu) {
        Policy old;
        old.swap(policy);
        bool matches=seq==next && setup==actual && views.size()==2;
        setup.clear();
        if (!matches) return {};
        auto it=old.find(views[0]+views[1]);
        if (it==old.end()) return {};
        const auto wanted=uci(it->second);
        for (auto m:menu) if (uci(m)==wanted) return m;
        return {};
    }
};

struct Decision {
    Move move;
    Result result;
    size_t completed=0;
    bool expired=false;
};

inline Decision select(const std::vector<State>& roots,Move native,double deadline) {
    Decision out{native,{},0,false};
    if (roots.empty()) return out;
    for (const auto& r:roots) if (r.halfmove!=0) return out;
    auto menu=actions(roots.front());
    try {
        auto baseline=evaluate(roots,native,deadline);
        out.result=baseline;
        auto best=baseline.floors;
        std::sort(best.begin(),best.end());
        auto base=uci(native);
        std::vector<std::pair<int,std::string>> order;
        for (auto m:menu) {
            auto name=uci(m);
            if (name==base) continue;
            int checks=0;
            for (const auto& r:roots) {
                check_time(deadline);
                const auto b=apply(r,m);
                const U king=b.pieces[5]&b.colors[b.turn];
                if (king && attacked(b,__builtin_ctzll(king),r.turn)) ++checks;
            }
            order.emplace_back(-checks,name);
        }
        std::sort(order.begin(),order.end());
        for (const auto& entry:order) {
            auto m=parse_move(entry.second);
            // A single perfect-information witness can exclude a move cheaply.
            auto upper=evaluate({roots.front()},m,deadline).floors.front();
            if (upper<baseline.floors.front() || upper<best.front()) {++out.completed;continue;}
            auto result=evaluate(roots,m,deadline);
            ++out.completed;
            bool strict=false, safe=true;
            for (size_t i=0;i<roots.size();++i) {
                safe &= result.floors[i]>=baseline.floors[i];
                strict |= result.floors[i]>baseline.floors[i];
            }
            if (!strict || !safe) continue;
            auto score=result.floors;
            std::sort(score.begin(),score.end());
            if (score>best || (score==best && entry.second<uci(out.move))) {
                best=std::move(score);out.move=m;out.result=std::move(result);
            }
        }
    } catch(const Deadline&) { out.expired=true; }
    return out;
}

inline Move play(Agent& bot,Move ordinary,size_t seq,const std::string& actual,const std::vector<std::string>& views,
                 double hard,Pending& pending,Metrics& metrics) {
    auto& roots=bot.belief.states;
    if (roots.empty()) {pending={};return ordinary;}
    if (auto committed=pending.consume(seq,actual,views,actions(roots.front()))) {
        metrics.flag("exchangeFollowed",true);
        return *committed;
    }
    if (roots.size()>64 || bot.belief.overflow_updates || views.size()!=2) return ordinary;
    auto own_pieces=[&](const std::string& v){
        return std::count_if(v.begin(),v.end(),[&](char c){
            return roots.front().turn ? c>='A'&&c<='Z' : c>='a'&&c<='z';});
    };
    if (own_pieces(views[0])-own_pieces(views[1])!=1) return ordinary;
    auto start=now();
    auto decision=select(roots,ordinary,std::min(hard-.04,start+.25));
    metrics.set("exchangeWorlds",roots.size());
    metrics.set("exchangeSeconds",now()-start);
    metrics.set("exchangeCompleted",decision.completed);
    metrics.flag("exchangeDeadline",decision.expired);
    metrics.text("exchangeOrdinary",uci(ordinary));
    if (uci(decision.move)!=uci(ordinary)) {
        pending.setup=uci(decision.move);
        pending.next=seq+1;
        pending.policy=std::move(decision.result.policy);
        metrics.flag("exchangeSwitch",true);
    }
    return decision.move;
}
}
