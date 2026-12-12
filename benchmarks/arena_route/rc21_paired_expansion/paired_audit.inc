// Included inside namespace obscuro, after Node, Root and Group.
namespace rc21 {
enum class Coverage : unsigned { unopened, leaf, expanded, terminal };

inline bool same_move(const Move& a, const Move& b) {
    return a.from == b.from && a.to == b.to && a.promotion == b.promotion;
}

inline bool same_menu(const std::vector<Move>& a, const std::vector<Move>& b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(), same_move);
}

// Every non-root Trail edge is constructed in expand/publish from a complete
// legal action and both resulting views. The only missing part can precede the
// first board in the trail. The standard initial position has no hidden prefix;
// its legal first-ply successors identify White's move unambiguously by full FEN.
inline bool verified_history(const Node& node) {
    if (!node.trail || !(node.board == node.trail->position)) return false;
    const int anchor_ply = ply(node.board) - node.trail->depth;
    if (anchor_ply < 0 || anchor_ply > 1) return false;
    auto anchor = node.trail.get();
    while (anchor->previous) anchor = anchor->previous.get();
    if (ply(anchor->position) != anchor_ply) return false;
    static const State start = from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    if (anchor_ply == 0) return anchor->position == start;
    static const auto first = [] {
        std::unordered_map<State,unsigned,Hash> counts;
        for (const auto& move : actions(start)) ++counts[::apply(start,move)];
        return counts;
    }();
    const auto it = first.find(anchor->position);
    return it != first.end() && it->second == 1;
}

inline Coverage coverage(const Node& parent, size_t reply) {
    if (parent.children.empty()) return Coverage::unopened;
    const auto& child = *parent.children.at(reply);
    if (child.terminal) return Coverage::terminal;
    return child.children.empty() ? Coverage::leaf : Coverage::expanded;
}

inline bool resolved(Coverage c) {
    return c == Coverage::expanded || c == Coverage::terminal;
}

inline bool terminal_if_opened(const Node& parent, Move reply) {
    const State board = ::apply(parent.board,reply);
    if (terminal(board).has_value()) return true;
    if (board.halfmove < 4) return false;
    const auto next = std::make_shared<Trail>(Trail{board,parent.trail,parent.trail->depth+1});
    return repeated(next);
}

struct Audit {
    bool searched = false;
    size_t on_path = 0, verified = 0, eligible = 0, mismatches = 0;
    size_t common_replies = 0, mismatched_replies = 0, missing_terminal = 0;
    double total_mass = 0., verified_mass = 0., eligible_mass = 0., mismatch_mass = 0.;
    std::array<size_t,16> counts{};
    std::string preferred, alternative;

    void compare(const Node& left, const Node& right, bool defender, double mass) {
        if (left.terminal || right.terminal) return;
        if (left.histories[defender] != right.histories[defender]) return;
        if (observation(left.board,defender) != observation(right.board,defender)) return;
        // Published menus are sorted and checked by expand/publish. Generate a
        // read-only menu for an unopened branch without constructing tree nodes.
        const auto lnew = left.children.empty() ? actions(left.board) : std::vector<Move>{};
        const auto rnew = right.children.empty() ? actions(right.board) : std::vector<Move>{};
        const auto& lm = left.children.empty() ? lnew : left.info->actions;
        const auto& rm = right.children.empty() ? rnew : right.info->actions;
        if (lm.empty() || !same_menu(lm,rm)) return;
        ++eligible;
        eligible_mass += mass;
        const auto previous = mismatched_replies;
        for (size_t i = 0; i < lm.size(); ++i) {
            const auto a = coverage(left,i), b = coverage(right,i);
            ++counts[4 * unsigned(a) + unsigned(b)];
            ++common_replies;
            if (resolved(a) == resolved(b)) continue;
            const bool left_shallow = !resolved(a);
            const auto shallow = left_shallow ? a : b;
            if (shallow == Coverage::unopened &&
                terminal_if_opened(left_shallow ? left : right,lm[i])) {
                ++missing_terminal;
                continue;
            }
            ++mismatched_replies;
        }
        if (mismatched_replies > previous) {
            ++mismatches;
            mismatch_mass += mass;
        }
    }

    void inspect(const std::vector<Group>& groups, const std::shared_ptr<Info>& own,
                 bool me, const std::string& played) {
        searched = true;
        if (!own || own->player != me) throw std::logic_error("missing RC21 searched infoset");
        const size_t n = own->actions.size();
        size_t p = n, a = n;
        for (size_t i = 0; i < n; ++i) {
            if (uci(own->actions[i]) == played) { p = i; break; }
        }
        if (p == n) throw std::logic_error("RC21 played action missing");
        preferred = played;
        // All native action menus are sorted lexicographically by UCI.
        for (size_t i = 0; i < n; ++i) {
            if (i != p && (a == n || own->utilities[i] > own->utilities[a])) a = i;
        }
        if (a != n) alternative = uci(own->actions[a]);
        for (const auto& g : groups) for (size_t i = 0; i < g.roots.size(); ++i) {
            const auto& root = *g.roots[i].node;
            if (root.histories[me] != own->identity.second) continue;
            ++on_path;
            const double mass = g.prior * g.chance.at(i);
            total_mass += mass;
            if (!verified_history(root)) continue;
            ++verified;
            verified_mass += mass;
            if (a == n || mass <= 0.) continue;
            if (!root.info || !same_menu(root.info->actions,own->actions) ||
                root.children.size() != n) throw std::logic_error("RC21 unexpanded decision root");
            compare(*root.children[p],*root.children[a],!me,mass);
        }
    }

    void write(Metrics& m) const {
        m.flag("pairedAudit",true);
        m.flag("pairedAuditSearch",searched);
        m.flag("pairedEligible",eligible > 0);
        m.flag("pairedMismatch",mismatches > 0);
        m.set("pairedOnPathRoots",on_path);
        m.set("pairedVerifiedRoots",verified);
        m.set("pairedEligibleRoots",eligible);
        m.set("pairedMismatchRoots",mismatches);
        m.set("pairedCommonReplies",common_replies);
        m.set("pairedMismatchReplies",mismatched_replies);
        m.set("pairedMissingTerminal",missing_terminal);
        m.set("pairedVerifiedMass",total_mass > 0. ? verified_mass / total_mass : 0.);
        m.set("pairedEligibleMass",total_mass > 0. ? eligible_mass / total_mass : 0.);
        m.set("pairedMismatchMass",total_mass > 0. ? mismatch_mass / total_mass : 0.);
        m.fields["pairedCoverage"] = array_json(Vec(counts.begin(),counts.end()));
        m.text("pairedPreferred",preferred);
        m.text("pairedAlternative",alternative);
    }
};
} // namespace rc21
