        // All expansion workers have joined, and the original settlement has completed.
        const uint64_t ordinaryUpdates=iterations-bi;
        const char* flag=std::getenv("FOGITOS_RC4_SOLVER_TOPUP");
        const bool topupEnabled=flag && std::string(flag)=="1";
        size_t ordinaryChoice=0;
        if(topupEnabled){
            RNG copied=rng;
            const Vec policy=purified(actual->rm.strategy,stable,pmax==0.);
            ordinaryChoice=pmax==0.?draw(policy,copied):size_t(std::max_element(policy.begin(),policy.end())-policy.begin());
        }
        const double topupStart=now();
        const double topupBudget=(topupEnabled && parallel && !rounds && ordinaryUpdates<61000 && actual->actions.size()>1)
            ?std::clamp((deadline-topupStart-20.)/10.,0.,4.):0.;
        uint64_t extraUpdates=0;
        double topupSeconds=0.;
        if(topupBudget>0.){
            const double end=topupStart+topupBudget;
            double lastPass=0.;
            while(ordinaryUpdates+extraUpdates<61000 && now()+lastPass<end){
                const double started=now();
                iteration();
                ++extraUpdates;
                record_support();
                lastPass=now()-started;
            }
            topupSeconds=now()-topupStart;
        }
