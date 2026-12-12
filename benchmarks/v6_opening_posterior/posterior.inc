// Included after Group in the staged submitted-v6 search.
struct OpeningPosterior {
    using Weights = std::map<std::string,double>;
    std::map<std::string,Weights> tables;
    std::string key;
    bool matched = false;
    double represented = 0., transfer = 0.;
    size_t roots_matched = 0;

    OpeningPosterior() {
        const char* name = std::getenv("FOW_OPENING_POSTERIOR");
        if (!name || !*name) return;
        std::ifstream file(name);
        if (!file) throw std::runtime_error("Missing opening posterior table");
        std::string line;
        while (std::getline(file,line)) {
            auto first = line.find('\t'), second = line.find('\t',first+1);
            if (first==line.npos || second==line.npos) throw std::runtime_error("Invalid posterior row");
            auto& cell = tables[line.substr(0,first)];
            double mass = std::stod(line.substr(second+1));
            if (!(mass>0 && mass<=1.0000001) ||
                !cell.emplace(line.substr(first+1,second-first-1),mass).second)
                throw std::runtime_error("Invalid or duplicate opening probability");
        }
        for (const auto& cell:tables) {
            double sum=0.;
            for (const auto& entry:cell.second) sum+=entry.second;
            if (std::abs(sum-1.)>1e-8) throw std::runtime_error("Unnormalized opening table");
        }
        if (tables.empty()) throw std::runtime_error("Empty opening table");
    }

    void adjust(std::vector<Group>& groups,bool me,Hist actual,double previous_value) {
        matched=false; represented=transfer=0.; roots_matched=0;
        auto found=tables.find(key);
        if (found==tables.end()) return;
        matched=true;
        const auto& empirical=found->second;
        // Different remembered paths may reach the same FEN. Count every
        // sampled copy before splitting that board's empirical probability.
        std::map<std::string,size_t> copies;
        std::vector<std::vector<std::string>> names(groups.size());
        double actual_mass=0.;
        for (size_t gi=0;gi<groups.size();++gi) {
            const auto& g=groups[gi];
            for (size_t i=0;i<g.roots.size();++i) {
                auto& node=*g.roots[i].node;
                std::string name;
                if (node.histories[me]==actual) {
                    actual_mass+=g.prior*g.chance[i];
                    name=to_fen(node.board);
                    if (empirical.count(name)) { ++copies[name]; ++roots_matched; }
                }
                names[gi].push_back(std::move(name));
            }
        }
        for (const auto& entry:copies) represented+=empirical.at(entry.first);
        if (represented==0. || actual_mass==0.) return;
        double total=0.;
        for (size_t gi=0;gi<groups.size();++gi) {
            auto& g=groups[gi];
            Vec joint;
            double group_mass=0.;
            for (size_t i=0;i<g.roots.size();++i) {
                const auto& fen=names[gi][i];
                double old=g.prior*g.chance[i], mass=old;
                if (!fen.empty()) {
                    auto p=empirical.find(fen);
                    double target=p==empirical.end()?0.:actual_mass*p->second/(represented*copies.at(fen));
                    mass=.5*(old+target);
                }
                transfer+=.5*std::abs(old-mass);
                joint.push_back(mass);
                group_mass+=mass;
            }
            if (group_mass>0.) {
                for (double& z:joint) z/=group_mass;
                g.chance=std::move(joint);
            }
            // Alternate values use the same conditional distribution as entry.
            g.alt=0.;
            for (size_t i=0;i<g.roots.size();++i) {
                const auto& r=g.roots[i];
                g.alt+=g.chance[i]*r.alternate.value_or(std::min(r.node->value,previous_value));
            }
            g.prior=group_mass;
            total+=group_mass;
        }
        if (std::abs(total-1.)>1e-7) throw std::runtime_error("Posterior lost probability mass");
    }
};

