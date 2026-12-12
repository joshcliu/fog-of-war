// Optional observation probes and paired probability override for the research replay.
// The stock pass uses frozen probabilities. Its native depth-one refinements are
// cached, so the second pass is independent of wall-clock/worker completion order.
#include <map>

struct ReplayParent {
    std::string view;
    std::vector<std::string> moves;
    std::vector<float> prior,prob;
    bool identity=false;
};
struct ReplayHooks {
    std::vector<std::vector<float>> refined;
    std::map<size_t,ReplayParent> selected;
    size_t refined_count=0;
    bool apply=false;
    void select(const std::vector<float>& weights,size_t n){
        std::vector<size_t> ids;
        for(size_t i=0;i<refined.size();++i)if(!refined[i].empty())ids.push_back(i);
        refined_count=ids.size();
        const size_t k=std::min(size_t(64),ids.size());
        std::partial_sort(ids.begin(),ids.begin()+k,ids.end(),[&](size_t a,size_t b){
            const float wa=weights.size()==n?weights[a]:1.f,wb=weights.size()==n?weights[b]:1.f;
            return wa==wb?a<b:wa>wb;
        });
        for(size_t j=0;j<k;++j)selected.emplace(ids[j],ReplayParent{});
    }
};
static ReplayHooks* replay_hooks=nullptr;
