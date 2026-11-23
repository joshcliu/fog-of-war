// Speculative rows carry no histories, reach weights, or solver updates.
#pragma once
namespace obscuro {
struct BoardWork {
    std::vector<Move> moves;
    std::vector<State> children;
    std::vector<std::array<std::string,2>> views;
    Vec values;
    bool indexed=false, before_close=false;
};

class StreamedBoards final : public BoardStream {
    struct Job { State board; bool indexed; };
    std::mutex lock;
    std::condition_variable ready;
    std::deque<Job> queue;
    std::vector<std::thread> workers;
    std::unordered_set<State,Hash> scheduled;
    std::unordered_map<State,BoardWork,Hash> completed;
    std::vector<size_t> indices;
    size_t cursor=0, arrivals=0, early_offers=0;
    bool closing=false;
    double deadline;
    RNG sample;
    std::exception_ptr error;
    size_t done_early=0, done_indexed=0;
    void loop(Evaluator& engine) {
        try {
            for (;;) {
                Job job;
                {
                    std::unique_lock<std::mutex> guard(lock);
                    ready.wait(guard,[&]{return closing||!queue.empty();});
                    if(closing) return;
                    job=queue.front();
                    queue.pop_front();
                }
                if(now()>=deadline) return;
                if(terminal(job.board)) continue;
                BoardWork row;
                row.indexed=job.indexed;
                row.moves=actions(job.board);
                for(auto move:row.moves) {
                    auto child=::apply(job.board,move);
                    row.children.push_back(child);
                    row.views.push_back({observation(child,false),observation(child,true)});
                }
                row.values=engine.children(job.board,row.moves,row.children,deadline);
                std::lock_guard<std::mutex> guard(lock);
                row.before_close=!closing;
                if(row.indexed) ++done_indexed; else ++done_early;
                completed.emplace(job.board,std::move(row));
            }
        } catch(const Deadline&) {
            // A partial request is never published. Evaluator closes its UCI transaction.
        } catch(...) {
            std::lock_guard<std::mutex> guard(lock);
            error=std::current_exception();
        }
    }
    void offer(const State& board,bool indexed) {
        std::lock_guard<std::mutex> guard(lock);
        if(closing || (!indexed && queue.size()>=12) || !scheduled.insert(board).second) return;
        if(indexed) queue.push_front({board,true});
        else { queue.push_back({board,false}); ++early_offers; }
        ready.notify_one();
    }
public:
    size_t hits=0, preindex_hits=0, timely_hits=0, score_count=0;
    double max_error=0.;
    explicit StreamedBoards(const RNG& rng,double end):deadline(end),sample(rng) {}
    void start(std::vector<std::unique_ptr<Evaluator>>& engines) {
        for(auto& engine:engines)
            workers.emplace_back([this,e=engine.get()]{loop(*e);});
    }
    void accepted(const State& board) override {
        ++arrivals;
        if(early_offers<768 && (arrivals<=512 || arrivals%1024==0)) offer(board,false);
    }
    void count(size_t size) override {
        indices=sample_indices(size,std::min(size,size_t(256)),sample);
        std::sort(indices.begin(),indices.end());
        cursor=0;
    }
    void entry(size_t index,const State& board) override {
        if(cursor<indices.size() && indices[cursor]==index) { ++cursor; offer(board,true); }
    }
    void stop() {
        { std::lock_guard<std::mutex> guard(lock); closing=true; queue.clear(); }
        ready.notify_all();
        for(auto& worker:workers) if(worker.joinable()) worker.join();
    }
    ~StreamedBoards(){stop();}
    void check() const { if(error) std::rethrow_exception(error); }
    const BoardWork* find(const State& board) {
        auto item=completed.find(board);
        if(item==completed.end()) return nullptr;
        ++hits;
        preindex_hits+=!item->second.indexed;
        timely_hits+=item->second.before_close;
        return &item->second;
    }
    void measure(const Vec& native,const Vec& speculative) {
        if(native.size()!=speculative.size()) throw std::runtime_error("invalid speculative score vector");
        for(size_t i=0;i<native.size();++i) {
            if(!std::isfinite(native[i])||!std::isfinite(speculative[i])) throw std::runtime_error("nonfinite score");
            max_error=std::max(max_error,std::abs(native[i]-speculative[i]));
            ++score_count;
        }
    }
    void report(Metrics& m) const {
        m.set("offeredEnumeration",early_offers); m.set("compatibleEvents",arrivals);
        m.set("scoredEnumeration",done_early); m.set("scoredIndexed",done_indexed);
        m.set("rootHits",hits); m.set("enumerationHits",preindex_hits); m.set("readyAtCloseHits",timely_hits);
        m.set("scoreChecks",score_count); m.set("maxScoreError",max_error);
        m.set("preparedBoardsUsed",used.size()); m.set("finishedBoards",completed.size());
    }
    std::unordered_set<State,Hash> used;
};
} // namespace obscuro
