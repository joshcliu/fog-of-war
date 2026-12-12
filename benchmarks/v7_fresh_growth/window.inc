const char* selected = std::getenv("FOGITOS_FRESH_GROWTH");
        const std::string growthMode = selected ? selected : "ordinary";
        if (growthMode != "ordinary" && growthMode != "refine" && growthMode != "joint")
            throw std::runtime_error("Unknown fresh growth mode");
        const double ordinaryEnd = std::min(constructed + seconds, deadline);
        // Leave the ordinary settlement window and bank reserve intact.
        double grant = 0;
        if (parallel && !rounds && actual->actions.size() > 1 && growthMode != "ordinary") {
            grant = std::clamp((deadline - ordinaryEnd - seconds * .1 - 20.) / 20., 0., 1.);
            if (grant < .025) grant = 0;
        }
        const double loop_end = ordinaryEnd + grant;
        const double workerEnd = growthMode == "joint" ? loop_end : ordinaryEnd;
        const double half = constructed + seconds / 2;
