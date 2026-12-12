// Offline report after final action selection. Do not read opponent replay inputs here.
if (const char* requested_ply = std::getenv("FOGITOS_FORECAST_PLY")) {
    if (ply(belief.states.front()) == std::stoi(requested_ply)) {
        struct Mass {double total=0., expanded=0., capture=0.;};
        std::map<std::string,Mass> cells;
        for (size_t r=0; r<weighted.size(); ++r) {
            const auto& root=weighted[r].first;
            if (weights[r]<=0.) continue;
            const auto before=observation(root->board,!me);
            for (size_t a=0; a<root->children.size(); ++a) {
                const auto& reply=root->children[a];
                if (reply->terminal) continue;
                const auto after=observation(reply->board,!me);
                const bool modeled=!reply->children.empty() && reply->info && reply->info->rm.updates>0;
                const auto legal=modeled ? reply->info->actions : actions(reply->board);
                const auto targets=sighting_captures(before,after,legal,!me);
                if (targets.empty()) continue;
                // Histories with the same boards can have different castling or en passant menus.
                std::string menu;
                for (auto move:legal) menu+=uci(move)+",";
                auto& mass=cells[uci(actual->actions[a])+"|"+before+"|"+after+"|"+menu];
                mass.total+=weights[r];
                if (!modeled) continue;
                mass.expanded+=weights[r];
                for (auto j:targets) mass.capture+=weights[r]*reply->info->rm.strategy[j];
            }
        }
        Metrics report;
        for (const auto& [key,mass]:cells)
            report.fields[key]=array_json({mass.total,mass.expanded,mass.capture});
        m.fields["forecastCells"]=report.json();
    }
}
