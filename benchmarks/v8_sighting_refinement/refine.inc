        const size_t ordinary_choice = [&](){
            if (!refine_enabled) return size_t(0);
            const auto policy = purified(actual->rm.strategy, stable, pmax == 0.);
            RNG copy = rng; // Keep the same draw for both policies and for live play.
            return pmax == 0. ? draw(policy,copy) :
                size_t(std::max_element(policy.begin(),policy.end()) - policy.begin());
        }();
        const double refine_start = now();
        const double allowance = sighting_refinement_budget(refine_enabled, sight.directed,
            rounds, bank_at_search - (refine_start-start), deadline-refine_start);
        int extra_passes = 0;
        double extra_elapsed = 0.;
        if (allowance > 0.) {
            const double until = refine_start + allowance;
            double predicted = last_settle_pass;
            while (now() + predicted < until) {
                const double pass_start = now();
                iteration(); // Expansion workers have joined. Re-solve the same tree.
                ++extra_passes;
                record_support();
                predicted = now() - pass_start;
            }
            extra_elapsed = now() - refine_start;
        }
