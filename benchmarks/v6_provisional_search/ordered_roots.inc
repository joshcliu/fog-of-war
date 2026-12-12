// One producer prepares moves and commits roots in their original order.
// One consumer owns the existing evaluator for the entire construction phase.
struct PreparedRoot {
    NodePtr node;
    std::vector<Move> list;
    std::vector<NodePtr> children;
    std::vector<State> boards;
    Vec threat_scores;
    explicit PreparedRoot(NodePtr root):node(std::move(root)) {}
};

class RootScorer {
    using Job=std::packaged_task<Vec()>;
    std::deque<Job> jobs;
    std::mutex lock;
    std::condition_variable ready;
    bool closing=false;
    std::thread worker;

    void loop() {
        for (;;) {
            Job job;
            {
                std::unique_lock<std::mutex> guard(lock);
                ready.wait(guard,[this]{return closing||!jobs.empty();});
                if (closing) return;
                job=std::move(jobs.front());
                jobs.pop_front();
            }
            job();
        }
    }
public:
    RootScorer():worker([this]{loop();}) {}
    ~RootScorer() {
        {
            std::lock_guard<std::mutex> guard(lock);
            closing=true;
            jobs.clear();
        }
        ready.notify_one();
        worker.join();
    }
    std::future<Vec> score(const std::shared_ptr<PreparedRoot>& work,Evaluator& evaluator,double deadline) {
        Job job([work,&evaluator,deadline]{
            check_time(deadline);
            return evaluator.children(work->node->board,work->list,work->boards,deadline);
        });
        auto result=job.get_future();
        {
            std::lock_guard<std::mutex> guard(lock);
            jobs.push_back(std::move(job));
        }
        ready.notify_one();
        return result;
    }
};

void expand_ordered_roots() {
    size_t count=0;
    for (const auto& r:roots) if (!r.node->terminal && r.node->children.empty() && ++count==2) break;
    if (count<2) {
        for(auto& r:roots) expand(r.node,*evaluators[0]);
        return;
    }
    using Pending=std::pair<std::shared_ptr<PreparedRoot>,std::future<Vec>>;
    std::deque<Pending> pending;
    RootScorer engine;
    auto publish_first=[&] {
        auto& item=pending.front();
        auto values=item.second.get();
        check_time(hard_deadline);
        publish_root(*item.first,std::move(values));
        pending.pop_front();
    };
    for (auto& r:roots) {
        check_time(hard_deadline);
        auto node=r.node;
        if (node->terminal||!node->children.empty()||node->expanding) continue;
        if (!pending.empty() && pending.front().first->node==node) continue;
        auto work=std::make_shared<PreparedRoot>(node);
        prepare_root(*work);
        pending.emplace_back(work,engine.score(work,*evaluators[0],hard_deadline));
        if (pending.size()==2) publish_first();
    }
    while (!pending.empty()) publish_first();
}
