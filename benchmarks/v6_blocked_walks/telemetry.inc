WalkLog all;
        for(const auto& log:walk_logs){
            all.attempts+=log.attempts;all.fresh+=log.fresh;all.terminal+=log.terminal;
            all.busy+=log.busy;all.race+=log.race;all.ordinary+=log.ordinary;
            all.offered+=log.offered;all.redirected+=log.redirected;all.sampled+=log.sampled;
            all.sampled_blocks+=log.sampled_blocks;all.wait_seconds+=log.wait_seconds;
            all.selection_seconds+=log.selection_seconds;all.blocked_seconds+=log.blocked_seconds;
        }
        m.set("walkAttempts",all.attempts);m.set("walkFresh",all.fresh);m.set("walkTerminal",all.terminal);
        m.set("walkBusy",all.busy);m.set("walkRace",all.race);m.set("walkPublished",all.ordinary);
        m.set("walkOffers",all.offered);m.set("walkRedirected",all.redirected);
        m.set("walkSampled",all.sampled);m.set("walkSampledBlocks",all.sampled_blocks);
        m.set("walkWaitSeconds",all.wait_seconds);m.set("walkSelectionSeconds",all.selection_seconds);
        m.set("walkBlockedSeconds",all.blocked_seconds);
