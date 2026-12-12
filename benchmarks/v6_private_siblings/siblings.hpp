// Included inside obscuro, after Root and the native rule and search types.
struct PrivateSibling {
    State parent, factual, alternative;
    std::string actual, other, reply;
    Hist own_history;
};

class SiblingSearch {
public:
    enum Mode { disabled, shared, separate };
    Mode mode = disabled;
    std::vector<State> parents;
    std::vector<std::string> views;
    std::string actual;
    Hist prefix = 0;
    RNG rng{0};
    std::vector<PrivateSibling> witnesses;
    std::vector<std::pair<NodePtr, NodePtr>> attached;
    double discovery_seconds = 0.;
    bool timed = false, timed_out = false, audit = false;

    void begin(const Pool& belief, Hist history, std::string move, uint64_t seed,
               Mode setting, bool wall_clock, bool trace) {
        mode = setting;
        parents.clear(); views.clear(); witnesses.clear(); attached.clear();
        timed_out = false; discovery_seconds = 0.;
        if (mode == disabled) return;
        rng.seed(seed ^ 0xba2cec67c56bad83ULL);
        actual = std::move(move); prefix = history; timed = wall_clock; audit = trace;
        for (auto index : sample_indices(belief.states.size(), 64, rng))
            parents.push_back(belief.states[index]);
    }

    static bool live(const State& board) {
        return board.halfmove < 8 && !terminal(board).has_value();
    }

    static bool same_menu(const std::vector<Move>& a, const std::vector<Move>& b) {
        return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(),
            [](Move x, Move y) { return x.from == y.from && x.to == y.to && x.promotion == y.promotion; });
    }

    std::vector<PrivateSibling> discover(const std::vector<Root>& roots, bool me,
                                         Recall& recall, double hard_deadline) {
        std::vector<PrivateSibling> found;
        if (mode == disabled || views.size() != 2 || parents.empty() || actual == "-") return found;
        const double start = now(), stop = timed ? std::min(hard_deadline, start + .020) : hard_deadline;
        std::unordered_set<State,Hash> available;
        for (const auto& r : roots) if (r.fresh && r.node->board.turn == me) available.insert(r.node->board);
        for (const auto& parent : parents) {
            if (available.empty() || found.size() == 8 || now() >= stop) break;
            if (parent.turn != me || !live(parent)) continue;
            auto menu = actions(parent);
            auto played = std::find_if(menu.begin(), menu.end(), [&](Move m) { return uci(m) == actual; });
            if (played == menu.end()) continue;
            const State mid = apply(parent, *played);
            if (!live(mid) || observation(mid, me) != views.front()) continue;
            const auto seen = observation(mid, !me);
            const auto replies = actions(mid);
            std::shuffle(menu.begin(), menu.end(), rng);
            for (auto reply : replies) {
                if (found.size() == 8 || now() >= stop) break;
                const State factual = apply(mid, reply);
                if (!available.count(factual) || observation(factual, me) != views.back() || !live(factual)) continue;
                const auto later = observation(factual, !me);
                for (auto m : menu) {
                    if (now() >= stop) break;
                    const auto other = uci(m);
                    if (other == actual) continue;
                    const State alt_mid = apply(parent, m);
                    if (!live(alt_mid) || observation(alt_mid, !me) != seen ||
                        !same_menu(actions(alt_mid), replies)) continue;
                    const State alt = apply(alt_mid, reply);
                    if ((alt.colors == factual.colors && alt.pieces == factual.pieces) ||
                        !live(alt) || observation(alt, !me) != later) continue;
                    Hist own = recall.append(prefix, "a:" + other);
                    own = recall.append(own, "o:" + observation(alt_mid, me));
                    own = recall.append(own, "o:" + observation(alt, me));
                    found.push_back({parent, factual, alt, actual, other, uci(reply), own});
                    available.erase(factual);
                    break;
                }
            }
        }
        discovery_seconds = now() - start;
        timed_out = now() >= stop;
        return found;
    }

    void report(Metrics& m) const {
        if (mode == disabled) return;
        size_t coupled = 0;
        for (const auto& [primary, sibling] : attached) {
            std::unordered_set<Info*> policies;
            for (const auto& child : primary->children)
                if (child->info && child->info->actions.size() > 1) policies.insert(child->info.get());
            if (std::any_of(sibling->children.begin(), sibling->children.end(), [&](const auto& child) {
                return child->info && policies.count(child->info.get());
            })) ++coupled;
        }
        m.set("siblingPairs", attached.size()); m.set("siblingCoupledPairs", coupled);
        m.set("siblingDiscoverySeconds", discovery_seconds); m.flag("siblingCutoff", timed_out);
        if (audit) {
            std::string rows = "[";
            for (const auto& w : witnesses) {
                if (rows.size() > 1) rows += ",";
                rows += "[" + quote(to_fen(w.parent)) + "," + quote(w.actual) + "," + quote(w.other) +
                        "," + quote(w.reply) + "," + quote(to_fen(w.factual)) + "," +
                        quote(to_fen(w.alternative)) + "]";
            }
            m.fields["siblingWitnesses"] = rows + "]";
        }
    }
};
