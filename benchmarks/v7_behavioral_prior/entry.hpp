// Included in the staged v7 solver after Group is defined.
struct BehavioralEntry {
    using Mass = std::map<std::string,double>;
    std::map<std::string,Mass> table;
    Mass before, after;
    bool matched=false, applied=false;

    void load(const char* name) {
        if (!name || !*name) return;
        std::ifstream file(name);
        if (!file) throw std::runtime_error("Missing behavioral entry table");
        std::string key,diagram;
        double p;
        while (file >> key >> diagram >> p) {
            if (!(p>0. && p<=1.) || !table[key].emplace(diagram,p).second)
                throw std::runtime_error("Invalid behavioral entry");
        }
        if (!file.eof() || table.empty()) throw std::runtime_error("Malformed behavioral entry table");
        for (const auto& row:table) {
            double sum=0.;
            for (const auto& entry:row.second) sum+=entry.second;
            if (row.second.size()<2 || row.second.size()>24 || std::abs(sum-1.)>1e-9)
                throw std::runtime_error("Invalid behavioral entry support");
        }
    }

    static std::string placement(const State& board) {
        std::string name=to_fen(board);
        name.resize(name.find(' '));
        name.erase(std::remove(name.begin(),name.end(),'~'),name.end());
        return name;
    }

    void adjust(const std::string& key,std::vector<Group>& groups,bool me,Hist actual,double previous) {
        matched=false; applied=false; before.clear(); after.clear();
        auto it=table.find(key);
        if (it==table.end()) return;
        matched=true;
        const auto& target=it->second;
        std::vector<std::vector<std::string>> names(groups.size());
        double total=0.;
        for (size_t g=0;g<groups.size();++g) {
            auto& group=groups[g];
            for (size_t i=0;i<group.roots.size();++i) {
                const auto& node=*group.roots[i].node;
                std::string diagram;
                if (node.histories[me]==actual) {
                    diagram=placement(node.board);
                    const double mass=group.prior*group.chance[i];
                    before[diagram]+=mass;
                    total+=mass;
                }
                names[g].push_back(std::move(diagram));
            }
        }
        if (before.size()!=target.size() || total<=0.) return;
        for (const auto& b:before)
            if (!(b.second>0.) || !target.count(b.first)) return;
        for (auto& b:before) {
            b.second/=total;
            after[b.first]=.5*(b.second+target.at(b.first));
        }
        double sum=0.;
        for (size_t g=0;g<groups.size();++g) {
            auto& group=groups[g];
            if (group.prior==0.) continue;
            Vec joint(group.roots.size());
            double new_prior=0.;
            for (size_t i=0;i<joint.size();++i) {
                const auto& name=names[g][i];
                joint[i]=group.prior*group.chance[i];
                if (!name.empty()) joint[i]*=after.at(name)/before.at(name);
                new_prior+=joint[i];
            }
            if (!(new_prior>0.)) throw std::runtime_error("Vanishing entry group");
            group.prior=new_prior;
            group.alt=0.;
            for (size_t i=0;i<joint.size();++i) {
                group.chance[i]=joint[i]/new_prior;
                const auto& root=group.roots[i];
                group.alt+=group.chance[i]*root.alternate.value_or(std::min(root.node->value,previous));
            }
            sum+=new_prior;
        }
        if (std::abs(sum-1.)>1e-7) throw std::runtime_error("Entry probability lost mass");
        applied=true;
    }

    void log(Metrics& m,bool detailed) const {
        m.flag("entryKey",matched); m.flag("entryApplied",applied);
        if (!applied) return;
        double tv=0.;
        std::string rows;
        for (const auto& b:before) {
            tv+=.5*std::abs(b.second-after.at(b.first));
            if (detailed) rows+=b.first+" "+number(b.second)+" "+number(after.at(b.first))+"\n";
        }
        m.set("entryMassMoved",tv);
        if (detailed) m.text("entryPosterior",rows);
    }
};
