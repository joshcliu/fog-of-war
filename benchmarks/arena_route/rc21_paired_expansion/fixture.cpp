#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>

using namespace obscuro;

size_t index_of(const Node& node, const std::string& uci_move) {
    const auto& moves = node.info->actions;
    for (size_t i = 0; i < moves.size(); ++i) if (uci(moves[i]) == uci_move) return i;
    throw std::logic_error("missing fixture move " + uci_move);
}

int main() {
    initialize();
    Recall recall;
    RNG rng(48152);
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    evaluators.push_back(std::make_unique<Evaluator>("",true));
    Search s(true,recall,evaluators,rng);
    auto& evaluator = *evaluators.front();
    auto start = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    auto root = s.leaf(start,{0,0});
    assert(rc21::verified_history(*root));
    assert(s.expand(root,evaluator));
    const auto e4 = index_of(*root,"e2e4"), d4 = index_of(*root,"d2d4");
    auto left = root->children[e4], right = root->children[d4];
    assert(rc21::verified_history(*s.leaf(left->board,{0,0})));
    assert(left->histories[false] == right->histories[false]);
    assert(s.expand(left,evaluator));
    const auto defense = index_of(*left,"e7e5");
    auto after_defense = left->children[defense];
    assert(rc21::verified_history(*after_defense));
    assert(!rc21::verified_history(*s.leaf(after_defense->board,{0,0})));
    assert(s.expand(after_defense,evaluator));

    Group g;
    g.roots.emplace_back(root);
    g.chance = {1.};
    g.prior = 1.;
    root->info->utilities[d4] = 1.;
    rc21::Audit normal;
    normal.inspect({g},root->info,true,"e2e4");
    assert(normal.preferred == "e2e4" && normal.alternative == "d2d4");
    assert(normal.eligible == 1 && normal.mismatches == 1 && normal.mismatch_mass == 1.);
    assert(normal.mismatched_replies == 1 && normal.counts[8] == 1);
    rc21::Audit reverse;
    reverse.compare(*right,*left,false,1.);
    assert(reverse.counts[2] == 1 && reverse.mismatched_replies == 1);

    assert(s.expand(right,evaluator));
    rc21::Audit leaf;
    leaf.compare(*left,*right,false,1.);
    assert(leaf.counts[9] == 1 && leaf.mismatched_replies == 1);
    assert(s.expand(right->children[defense],evaluator));
    rc21::Audit matched;
    matched.compare(*left,*right,false,1.);
    assert(matched.eligible == 1 && matched.mismatches == 0 && matched.counts[10] == 1);
    const auto h = right->histories[false];
    right->histories[false] = recall.append(h,"a:synthetic_fixture");
    rc21::Audit distinct;
    distinct.compare(*left,*right,false,1.);
    assert(distinct.eligible == 0);
    right->histories[false] = h;
    // Give this node a deliberately different stored menu while preserving its
    // visible board and history. A legitimate comparison must reject it.
    auto pruned = right->info->actions;
    pruned.pop_back();
    right->info = std::make_shared<Info>(Identity{false,h},std::move(pruned));
    rc21::Audit different_menu;
    different_menu.compare(*left,*right,false,1.);
    assert(different_menu.eligible == 0);

    // Black's ...a7-a6 leaves its king on the rook line; ...Kf7 escapes.
    auto threat = s.leaf(from_fen("3R1k2/p7/8/8/8/8/8/K7 b - - 0 5"),{0,0});
    assert(rc21::terminal_if_opened(*threat,parse_move("a7a6")));
    assert(!rc21::terminal_if_opened(*threat,parse_move("f8f7")));
    auto exact = s.leaf(threat->board,{0,0});
    assert(s.expand(exact,evaluator));
    rc21::Audit exact_both;
    exact_both.compare(*exact,*threat,false,1.);
    assert(exact_both.missing_terminal > 0 && exact_both.mismatched_replies == 0);
    assert(exact_both.counts[12] == exact_both.missing_terminal);
}
