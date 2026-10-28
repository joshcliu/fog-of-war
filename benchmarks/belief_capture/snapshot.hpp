// Diagnostic-only capture after an existing retry has already failed.
#ifndef FOW_RETRY_SNAPSHOT_V1_HPP
#define FOW_RETRY_SNAPSHOT_V1_HPP
#include <filesystem>
#include <fstream>

namespace obscuro {
inline bool ordered_pool_equal(const Pool& a,const Pool& b) {
    return a.side==b.side && a.started==b.started && a.pending==b.pending &&
        a.capacity==b.capacity && a.states==b.states;
}
inline void write_pool(std::ostream& out,const Pool& pool,const std::string& view) {
    out<<"FOW_RETRY_POOL_V1\n"<<pool.side<<' '<<pool.started<<' '<<pool.pending<<' '
       <<pool.capacity<<' '<<pool.states.size()<<'\n'<<view<<'\n';
    for(const auto& s:pool.states) {
        for(auto x:s.pieces)out<<x<<' ';
        for(auto x:s.colors)out<<x<<' ';
        out<<s.promoted<<' '<<s.rights<<' '<<s.halfmove<<' '<<s.fullmove<<' '<<s.ep<<' '<<s.turn<<'\n';
    }
    if(!out)throw std::runtime_error("Snapshot write failed");
}
inline std::pair<Pool,std::string> read_pool(std::istream& in) {
    std::string magic,view;bool side,started,pending;size_t capacity,count;
    in>>magic>>side>>started>>pending>>capacity>>count>>view;
    if(!in||magic!="FOW_RETRY_POOL_V1"||capacity!=1000000||count==0||count>4096||
       view.size()!=64||view.find_first_not_of("?-pnbrqkPNBRQK")!=std::string::npos)
        throw std::runtime_error("Invalid snapshot header");
    Pool pool(side,capacity);pool.started=started;pool.pending=pending;pool.states.resize(count);
    for(auto& s:pool.states) {
        for(auto& x:s.pieces)in>>x;
        for(auto& x:s.colors)in>>x;
        in>>s.promoted>>s.rights>>s.halfmove>>s.fullmove>>s.ep>>s.turn;
    }
    std::string extra;if(!in||(in>>extra))throw std::runtime_error("Invalid snapshot states");
    return {std::move(pool),view};
}
struct RetryCapture {
    std::optional<Pool> saved;
    std::string view;
    uint64_t seed_value=0;
    Metrics metadata;
    bool done=false;
    double copy_seconds=0;
    void remember(const Pool& pool,const std::string& private_view,uint64_t seed,int decision,
                  double remaining,double turn_left,const std::string& initial_reason) {
        if(done||saved||pool.error!="deadline")return;
        double begin=now();saved=pool;view=private_view;seed_value=seed;
        metadata.text("seed",std::to_string(seed));metadata.flag("side",pool.side);
        metadata.set("decisionIndex",decision);metadata.set("clockAtPrompt",remaining);
        metadata.set("turnRemainingAfterFailure",turn_left);metadata.set("states",pool.states.size());
        metadata.set("liveGenerated",pool.generated);metadata.text("initialReason",initial_reason);
        metadata.text("liveRetryError",pool.error);metadata.text("privateView",view);
        copy_seconds=now()-begin;
    }
    void flush(const std::string& directory,Metrics& metrics) {
        if(directory.empty()||!saved)return;
        double begin=now();
        std::filesystem::path base=std::filesystem::path(directory)/
            (std::to_string(seed_value)+(saved->side?"-white":"-black"));
        auto pool_path=base.string()+".pool",meta_path=base.string()+".json";
        if(std::filesystem::exists(pool_path)||std::filesystem::exists(meta_path))
            throw std::runtime_error("Refusing to overwrite retry snapshot");
        std::ofstream output(pool_path);write_pool(output,*saved,view);output.close();
        if(!output)throw std::runtime_error("Snapshot close failed");
        double elapsed=copy_seconds+now()-begin;
        metadata.set("captureSeconds",elapsed);metadata.text("poolFile",pool_path);
        std::ofstream meta(meta_path);meta<<metadata.json()<<'\n';meta.close();
        if(!meta)throw std::runtime_error("Snapshot metadata write failed");
        metrics.text("retrySnapshot",pool_path);
        // Includes metadata serialization; counted in the original decision clock.
        saved.reset();done=true;
        metrics.set("retryCaptureSeconds",copy_seconds+now()-begin);
    }
};
}
#endif
