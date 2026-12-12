// A timed extension can expire after our PRM update but before the opponent's.
// Restore the interrupted iteration; earlier complete passes and published
// menus remain legal carried work.
namespace rc21 {
struct PassJournal {
    struct Saved {Info* info; PRM rm; Vec utilities, cf;};
    std::vector<Saved> changed;
    std::vector<Node*> fresh;
    bool done=false;
    void save(Info& info) {changed.push_back({&info,info.rm,info.utilities,info.cf_values});}
    void commit() {done=true;}
    ~PassJournal() {
        if(done) return;
        for(auto it=changed.rbegin();it!=changed.rend();++it) {
            it->info->rm=std::move(it->rm);it->info->utilities=std::move(it->utilities);it->info->cf_values=std::move(it->cf);
        }
        for(auto* node:fresh) node->fresh=true;
    }
};
}
