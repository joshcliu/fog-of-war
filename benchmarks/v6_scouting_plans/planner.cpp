#include "belief.cpp"
#include "runtime.hpp"

using namespace obscuro;

struct Menu {
    std::vector<Move> moves;
    std::vector<State> children;
    Vec white_value;
    std::string key;
};

Menu evaluate(const State& state, Evaluator& engine) {
    Menu menu;
    menu.moves = actions(state);
    for (Move move : menu.moves) {
        menu.key += uci(move) + " ";
        menu.children.push_back(::apply(state, move));
    }
    menu.white_value = engine.children(state, menu.moves, menu.children);
    return menu;
}

struct Totals {
    std::string menu_key;
    Vec scores;
    void add(const Menu& menu, double weight) {
        if (scores.empty()) {
            menu_key = menu.key;
            scores.resize(menu.moves.size());
        }
        if (menu_key != menu.key || scores.empty()) throw std::logic_error("ambiguous legal menu");
        for (size_t i = 0; i < scores.size(); ++i) scores[i] += weight * menu.white_value[i];
    }
};

struct Plans {
    std::map<std::string, Totals> coarse, informed;
    double terminal_value = 0.;
    void add(const Menu& menu, const std::string& observations, double signed_weight) {
        coarse[menu.key].add(menu, signed_weight);
        informed[observations].add(menu, signed_weight);
    }
    double value(const std::map<std::string, Totals>& groups) const {
        double result = terminal_value;
        for (const auto& [key, totals] : groups)
            result += *std::max_element(totals.scores.begin(), totals.scores.end());
        return result;
    }
};

struct ReplyWorld {
    std::string focal_view, opponent_view;
    Menu replies;
    double mass;
};

Plans plan(const std::vector<std::pair<State,double>>& roots, const std::string& action, Evaluator& engine) {
    bool side = roots.at(0).first.turn;
    double sign = side ? 1. : -1.;
    std::map<std::string, Totals> opponent;
    std::vector<ReplyWorld> worlds;
    Plans result;
    for (const auto& [root, mass] : roots) {
        auto legal = actions(root);
        auto it = std::find_if(legal.begin(), legal.end(), [&](Move m){ return uci(m) == action; });
        if (root.turn != side || it == legal.end() || terminal(root))
            throw std::logic_error("invalid private root or proposed move");
        State next = ::apply(root, *it);
        if (auto end = terminal(next)) {
            result.terminal_value += sign * mass * *end;
            continue;
        }
        auto opp_view = observation(next, !side);
        auto menu = evaluate(next, engine);
        opponent[opp_view].add(menu, -sign * mass);
        worlds.push_back({observation(next,side), opp_view, std::move(menu), mass});
    }
    for (const auto& world : worlds) {
        const Vec& scores = opponent.at(world.opponent_view).scores;
        std::vector<size_t> order(scores.size());
        std::iota(order.begin(), order.end(), 0);
        std::stable_sort(order.begin(),order.end(),[&](size_t a,size_t b){return scores[a]>scores[b];});
        for (size_t rank = 0; rank < std::min<size_t>(2, order.size()); ++rank) {
            double weight = world.mass * (order.size()==1 ? 1. : rank==0 ? .75 : .25);
            const State& next = world.replies.children.at(order[rank]);
            if (auto end = terminal(next)) {
                result.terminal_value += sign * weight * *end;
            } else {
                result.add(evaluate(next,engine), world.focal_view + observation(next,side), sign * weight);
            }
        }
    }
    return result;
}

void contract() {
    Menu left, right;
    left.moves.resize(2); right.moves.resize(2);
    left.key=right.key="a b "; left.white_value={1.,-1.}; right.white_value={-1.,1.};
    for (bool separate : {false,true}) {
        Plans p;
        p.add(left,"seen-a",.5);
        p.add(right,separate ? "seen-b" : "seen-a",.5);
        if (p.value(p.coarse)!=0. || p.value(p.informed)!=(separate ? 1. : 0.))
            throw std::logic_error("private grouping contract failed");
    }
}

int main(int argc, char** argv) {
    contract();
    if (argc==1) return 0;
    if (argc!=4) return 2;
    initialize();
    Evaluator engine(argv[1]);
    std::vector<std::pair<State,double>> roots;
    std::string fen;
    int copies = 0, total = 0;
    while (std::cin >> copies && std::getline(std::cin >> std::ws,fen)) {
        if (copies<=0) return 2;
        total += copies;
        roots.emplace_back(from_fen(fen),copies);
    }
    if (roots.empty() || total!=24) return 2;
    for (auto& entry : roots) entry.second /= total;
    Metrics result;
    for (int i=2;i<4;++i) {
        const Plans p = plan(roots,argv[i],engine);
        Metrics cell;
        double blind=p.value(p.coarse), eyes=p.value(p.informed);
        if (eyes+1e-9<blind || eyes>1.000001 || blind< -1.000001)
            throw std::logic_error("inconsistent continuation values");
        cell.set("shared",blind); cell.set("informed",eyes);
        cell.set("legalMenus",p.coarse.size()); cell.set("observationPairs",p.informed.size());
        result.fields[argv[i]]=cell.json();
    }
    result.set("stockfishCalls",engine.calls);
    std::cout<<result.json()<<std::endl;
}
