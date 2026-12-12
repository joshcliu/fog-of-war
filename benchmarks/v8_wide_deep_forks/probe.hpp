// Called on the acting player's private search after its common opening solve.
namespace wide_deep {
using namespace obscuro;

inline Metrics probe(Agent& agent, bool deep, const std::string& native, uint64_t seed) {
    const double start = now(), end = start + 1., expand_end = start + .75;
    auto& search = *agent.search;
    auto info = search.actual;
    if (!info || info->identity != Identity{search.me, agent.history})
        throw std::runtime_error("stale opening decision");
    struct Restore {
        double& field;
        double old;
        ~Restore() { field = old; }
    } restore{search.hard_deadline, search.hard_deadline};
    RNG rng(seed), commit_rng(seed + 1);
    std::vector<NodePtr> roots;
    std::vector<double> cumulative;
    double total = 0.;
    size_t shallow = 0, deeper = 0, attempts = 0, passes = 0, misses = 0;
    bool breadth_stalled=false;
    std::set<const Node*> touched;
    Vec action_weights = info->rm.strategy;
    for (double& w : action_weights) w = .8*w + .2/action_weights.size();
    std::string selected = native;
    try {
        for (auto& group : search.groups) {
            for (size_t i = 0; i < group.roots.size(); ++i) {
                check_time(expand_end);
                auto node = group.roots[i].node;
                double weight = group.reach*group.chance[i];
                if (node->histories[search.me] != agent.history || weight <= 0.) continue;
                if (node->info != info || node->children.size() != action_weights.size())
                    throw std::runtime_error("inconsistent private root");
                total += weight;
                roots.push_back(node);
                cumulative.push_back(total);
            }
        }
        search.hard_deadline = expand_end;
        while (now() < expand_end && total > 0.) {
            if (attempts%64==0 && search.memory_pressure()) break;
            if (misses>=256) {
                if (!deep || breadth_stalled || now()>=start+.375) break;
                breadth_stalled=true;
                misses=0;
            }
            const double q = std::generate_canonical<double,53>(rng)*total;
            auto pos = std::upper_bound(cumulative.begin(), cumulative.end(), q);
            size_t index = std::min<size_t>(pos - cumulative.begin(), roots.size()-1);
            const auto& root = roots[index];
            auto reply = root->children[draw(action_weights,rng)];
            ++attempts;
            ++misses;
            if (reply->terminal) continue;
            if (reply->children.empty()) {
                if (search.expand(reply,*search.evaluators.front())) {
                    ++shallow;
                    misses=0;
                    touched.insert(root.get());
                }
            }
            if (!deep || (!breadth_stalled && now()<start+.375) || reply->children.empty()) continue;
            // Reply weights come from the opponent's private information set.
            // Mix in exploration so an unsupported reply still has a chance.
            Vec distribution = reply->info->rm.strategy;
            for (size_t i=0; i<distribution.size(); ++i) {
                const auto& next=reply->children[i];
                double uncertainty=1.;
                auto view=search.infos.find({search.me,next->histories[search.me]});
                if (view!=search.infos.end()) {
                    auto& policy=view->second->rm.strategy;
                    uncertainty=1.-*std::max_element(policy.begin(),policy.end());
                }
                const bool eligible=!next->terminal && next->children.empty();
                distribution[i]=eligible ? (.9*distribution[i]+.1/distribution.size())*(1.+uncertainty) : 0.;
            }
            if (std::accumulate(distribution.begin(),distribution.end(),0.)<=0.) continue;
            distribution=normalized(std::move(distribution));
            auto follow = reply->children[draw(distribution,rng)];
            if (!follow->terminal && follow->children.empty() &&
                search.expand(follow,*search.evaluators.front())) {
                ++deeper;
                misses=0;
                touched.insert(root.get());
            }
        }
    } catch (const Deadline&) {}
    // Publish decisions only after a complete strategy update over the full tree.
    // Preserve the last completed move if the final update is interrupted.
    search.hard_deadline = end;
    std::vector<bool> stable(info->actions.size(),true);
    const double u = std::generate_canonical<double,53>(commit_rng);
    try {
        while (now() < end) {
            search.iteration();
            ++passes;
            for (size_t i=0; i<stable.size(); ++i) stable[i]=stable[i] && info->rm.strategy[i]>0.;
            auto policy=purified(info->rm.strategy,stable,search.pmax==0.);
            size_t choice=std::max_element(policy.begin(),policy.end())-policy.begin();
            if (search.pmax==0.) {
                double c=0.;
                for (size_t i=0; i<policy.size(); ++i) {
                    c+=policy[i];
                    if (u<c || i+1==policy.size()) { choice=i;break; }
                }
            }
            selected=uci(info->actions.at(choice));
        }
    } catch (const Deadline&) {}
    Metrics m;
    m.text("native",native);m.text("selected",selected);m.flag("deep",deep);
    m.set("rootPaths",roots.size());m.set("rootsTouched",touched.size());
    m.set("attempts",attempts);m.set("replyMenus",shallow);m.set("followupMenus",deeper);
    m.set("completedUpdates",passes);m.set("elapsed",now()-start);
    return m;
}
}
