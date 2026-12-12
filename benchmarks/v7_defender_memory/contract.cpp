#include "belief.cpp"
#include "search.hpp"
using namespace obscuro;

int main() {
    initialize();
    setenv("FOGITOS_SIGHT_MEMORY","1",1);
    Recall recall;
    std::vector<std::unique_ptr<Evaluator>> evaluators;
    RNG rng(40);
    Search search(true,recall,evaluators,rng,32);
    const State origin=Pool(true,1).states.front();
    const State middle=::apply(origin,parse_move("e2e4"));
    const State next=::apply(middle,parse_move("e7e5"));
    const std::string suffix="2|o"+observation(next,false);
    // Synthetic earlier sight tokens isolate transposed histories and normalization.
    search.witnesses={{origin,"0|oA",.75},{origin,"0|oB",.25}};
    search.advance_memory("e2e4",{observation(middle,true),observation(next,true)},infinity);
    auto histories=search.alternatives(next,suffix);
    if (histories.size()!=2 || std::abs(histories.begin()->second-.75)>1e-9)
        throw std::logic_error("conditioned history mixture");
    if (!search.alternatives(next,"1|oINVALID"+suffix.substr(1)).empty())
        throw std::logic_error("incompatible carried suffix");
    search.witnesses={{origin,"0|oA",1.}};
    search.advance_memory("e2e4",{std::string(64,'?'),observation(next,true)},infinity);
    if (!search.successors.empty()) throw std::logic_error("missed own post-move observation");
    search.witnesses={{origin,"0|oA",1.}};
    search.advance_memory("e2e4",{observation(middle,true),observation(next,true)},0.);
    if (!search.successors.empty() || !search.memoryTimedOut) throw std::logic_error("stale history");
    std::vector<SightingRow> rows={{0,"same","ab","current",.75,{.9,.1}},
                                   {1,"same","ab","current",.25,{0.,1.}}};
    auto answer=defender_replies(rows);
    if (answer[0].best!=0 || answer[1].best!=0 || answer[1].alternative!=0)
        throw std::logic_error("defender used a hidden board");
    rows[1].prior="different";
    rows[1].replyValues={.96,1.};
    answer=defender_replies(rows);
    if (answer[1].best!=1 || answer[1].alternative!=0) throw std::logic_error("missing credible defense");
    std::cout<<"history, private transitions, cutoff, group defense and alternative passed\n";
}
