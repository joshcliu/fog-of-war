// Pricing happens after v7 has evaluated each legal move on each fresh root,
// before the shared solver starts. Keep the original tree until assignment finishes.
void select_fresh_representatives(size_t first_fresh, const std::string& mode) {
    scouted_fresh = roots.size() - first_fresh;
    projection_expired = projection_abstained = false;
    projection_seconds = projection_error = 0.;
    if ((mode != "profiles64" && mode != "random64") || scouted_fresh <= 64) return;
    const double start = now(), end = std::min(hard_deadline - .025, start + .100);
    try {
        const size_t n = scouted_fresh, actions = actual->actions.size();
        std::vector<Vec> regrets(n, Vec(actions));
        Vec weights(n), distance(n, infinity), mass(n, 0.);
        std::vector<bool> kept(n, false);
        std::vector<size_t> nearest(n);
        for (size_t i=0; i<n; ++i) {
            check_time(end);
            const auto& r = roots[first_fresh+i];
            if (!r.fresh) throw std::logic_error("Carry entered the fresh suffix");
            if (r.node->terminal || r.node->info != actual || r.node->children.size()!=actions || !actions) {
                projection_abstained=true;
                projection_seconds=now()-start;
                return;
            }
            weights[i] = r.sampling_mass;
            if (!(weights[i]>0.) || !std::isfinite(weights[i])) throw std::logic_error("Invalid root mass");
            double best=-infinity;
            for (const auto& child:r.node->children) best=std::max(best,child->value);
            for (size_t j=0; j<actions; ++j) regrets[i][j]=best-r.node->children[j]->value;
        }
        // The first root can initialize the joint information set. Both rules keep it.
        // Use a private RNG copy so the selection step never advances search's RNG.
        RNG local=rng;
        size_t center=0;
        for (size_t c=0; c<64; ++c) {
            kept[center]=true;
            for (size_t i=0; i<n; ++i) {
                if ((i & 15)==0) check_time(end);
                if (kept[i]) continue;
                double d=0.;
                for (size_t j=0; j<actions; ++j)
                    d=std::max(d,std::abs(regrets[i][j]-regrets[center][j]));
                if (d<distance[i]) { distance[i]=d; nearest[i]=center; }
            }
            if (c+1==64) break;
            if (mode=="random64") {
                Vec remaining=weights;
                for (size_t i=0; i<n; ++i) if (kept[i]) remaining[i]=0.;
                center=std::discrete_distribution<size_t>(remaining.begin(),remaining.end())(local);
            } else {
                // Cover the largest remaining probability-weighted decision error.
                double highest=-1.;
                for (size_t i=0; i<n; ++i) if (!kept[i]) {
                    double priority=weights[i]*distance[i];
                    if (priority>highest) { highest=priority; center=i; }
                }
            }
        }
        double error=0.;
        for (size_t i=0; i<n; ++i) {
            mass[kept[i]?i:nearest[i]]+=weights[i];
            if (!kept[i]) error+=weights[i]*distance[i];
        }
        const double total=std::accumulate(weights.begin(),weights.end(),0.);
        if (std::abs(std::accumulate(mass.begin(),mass.end(),0.)-total)>1e-10*total)
            throw std::logic_error("Projection changed sampling mass");
        check_time(end);
        size_t dst=first_fresh;
        for (size_t i=0; i<n; ++i) if (kept[i]) {
            roots[first_fresh+i].sampling_mass=mass[i];
            if (dst!=first_fresh+i) roots[dst]=std::move(roots[first_fresh+i]);
            ++dst;
        }
        roots.erase(roots.begin()+dst,roots.end());
        fresh_roots=64;
        projection_error=error/total;
    } catch (const Deadline&) {
        projection_expired=true;
    }
    projection_seconds=now()-start;
}
