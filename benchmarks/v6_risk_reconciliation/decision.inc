const std::string risk_mode = [] {
        const char* mode = std::getenv("FOW_RISK_RECONCILE");
        return mode ? std::string(mode) : std::string("off");
    }();

    static bool immediate_loss(const State& after, bool mover) {
        if (!(after.pieces[5] & after.colors[!mover])) return false;
        const U king = after.pieces[5] & after.colors[mover];
        return king && attacked(after, __builtin_ctzll(king), !mover);
    }

    size_t reconcile(const Pool& belief, const WeightedRoots& current, const Vec& mass,
                     size_t native, double budget, Metrics& log) const {
        const double start = now();
        const double end = std::min(start + budget, hard_deadline - .015);
        size_t selected = native;
        log.text("riskNative", uci(actual->actions[native]));
        log.text("riskProposal", uci(actual->actions[native]));
        log.flag("riskComplete", false);
        log.flag("riskExpired", false);
        try {
            check_time(end);
            RNG survey(generation ^ 0x46abbd88e3ULL);
            const auto ids = sample_indices(belief.states.size(), 256, survey);
            const size_t n = actual->actions.size();
            std::vector<unsigned> hits(n);
            Vec killed(n), survive(n), continuation(n), base(n), adjusted(n), estimate(n);
            for (size_t id : ids) {
                check_time(end);
                for (size_t a=0; a<n; ++a) {
                    auto next = ::apply(belief.states[id], actual->actions[a]);
                    hits[a] += immediate_loss(next, me);
                }
            }
            // All child values must be evaluated under the same settled policy.
            uint64_t visits = 0;
            for (size_t i=0; i<current.size(); ++i) {
                if (mass[i] <= 0.) continue;
                check_time(end);
                const auto& children = current[i].first->children;
                if (children.size()!=n) throw std::logic_error("actual root action mismatch");
                for (size_t a=0; a<n; ++a) {
                    const auto& child = children[a];
                    if (immediate_loss(child->board, me)) killed[a] += mass[i];
                    else {
                        survive[a] += mass[i];
                        continuation[a] += mass[i]*value_visit(child,end,visits);
                    }
                }
            }
            for (size_t a=0; a<n; ++a) {
                base[a] = continuation[a] - killed[a];
                estimate[a] = risk_estimate(killed[a],hits[a],ids.size(),ids.size()==belief.states.size());
                adjusted[a] = survive[a]>1e-10 ? repriced(estimate[a],continuation[a]/survive[a]) : base[a];
            }
            check_time(end);
            for (size_t a=0; a<n; ++a) {
                const double margin = adjusted[a] - adjusted[native];
                const double old = base[a] - base[native];
                if (old<=1e-9 && margin>=.04 && margin-old>=.04 && adjusted[a]>adjusted[selected])
                    selected = a;
            }
            log.set("riskDraws",ids.size());
            log.set("riskNativeTree",killed[native]); log.set("riskNativeSurvey",double(hits[native])/ids.size());
            log.set("riskAlternativeTree",killed[selected]); log.set("riskAlternativeSurvey",double(hits[selected])/ids.size());
            log.set("riskOldMargin",base[selected]-base[native]);
            log.set("riskNewMargin",adjusted[selected]-adjusted[native]);
            log.text("riskProposal",uci(actual->actions[selected]));
            log.flag("riskComplete",true);
        } catch(const Deadline&) {
            log.flag("riskExpired",true);
            selected = native;
        }
        log.set("riskSeconds",now()-start);
        return selected;
    }
