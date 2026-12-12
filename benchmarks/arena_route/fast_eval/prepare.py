#!/usr/bin/env python3
"""Build the combined Fogitos candidate from frozen v7.

  prepare.py WORKSPACE [PACKAGE_NAME]     # expects WORKSPACE/v7-stock, WORKSPACE/sf-fast/src/stockfish
                                          # and decision_layer.hpp beside this file

Everything is opt-in through environment variables; with none set the worker plays as submitted v7
(on the rebuilt engine, which answers the old request with identical values).

Evaluation: FOW_EVAL_COMMAND=evalmoves asks the engine for one quiescence value per legal move in a
single pass. v7's `go depth 1` at MultiPV 256 returns the same values about 2.75 times slower.
Clock: FOW_SEARCH_CAP seconds per search (default 1); own moves up to FOW_SEARCH_EARLY_TURNS use
FOW_SEARCH_CAP_EARLY and moves up to FOW_SEARCH_MID_TURNS use FOW_SEARCH_CAP_MID.
Tree growth: FOW_EXPAND_PAUSE=k gives the two expansion workers priority on the tree lock and keeps
the solver off the tree for k times its last pass (at most 5 ms). Submitted v7's solver re-takes the
lock immediately, which leaves the workers about 40 attempts a second. Longer searches: FOW_EXPAND_PAUSE_CAP bounds how long the solver stays off the tree after a pass
(default 0.005 s, the first release's value; raise it so long searches keep growing). FOW_SOLVE_TAIL is
the last share of each search spent solving only. FOW_ADAPTIVE_BASE > 0 lets searches in the early and
mid phases end once the preferred move has been unchanged for FOW_ADAPTIVE_HOLD of the time so far.
Final move: FOW_HOLD_CHOICE=1 plays the move that was preferred for the longest over the second half of
the search instead of the one preferred at the instant it stops.
Clock guard: with FOW_CLOCK_SHARE > 0, a limit above one second is reduced to
(bank - FOW_CLOCK_RESERVE) / FOW_CLOCK_SHARE, never below one second. FOW_BUDGET_FROM_START=1 counts
set-up time against the limit, keeping at least 40% of it for the search itself.
Information in the search: FOW_LEAF_SEE adds that much to a leaf's value per square we see beyond what
the opponent sees, and FOW_LEAF_HIDE subtracts that much per piece of ours the opponent sees.
Workers: FOW_WORKERS sets the number of expansion workers, each with its own engine process
(default 2, as submitted).
History table: remembered observation histories are keyed by a 64-bit hash instead of their text,
and child boards and observation texts are built before the tree lock is taken.
Memory guard: expansion stops
for the rest of a search once remembered histories plus live tree nodes reach FOW_MAX_NODES, or the
worker's resident memory reaches FOW_MAX_RSS_MIB.
Sampled boards: FOW_ROOTS_EARLY and FOW_ROOTS_MID set the search's target in those phases (default 32).
Unseen attack credit: FOW_LEAF_SILENT=b adds b times the remaining distance to a win to the value of a
position reached by our move in which the enemy king is attacked by pieces of ours the opponent cannot see.
In arena games the defender loses at once to about a quarter of such attacks; the engine's value gives
them no credit.
Board model: FOW_BOARD_MODEL gives the weights of a fitted model of which compatible board is the true one
(features in Search::board_features). With it the plausibility share of the prior (FOW_PRIOR_LIKE) follows
exp(w . features). Twelve weights: the first model, over search boards only (analysis/board_model_fit.py).
Eleven weights: the model over the whole belief (analysis/board_model_fit2.py), which also drives the scan:
with FOW_SCAN_SHARE=f the search spends up to that share of its time valuing compatible boards that are not
search boards (at most FOW_SCAN_LIMIT, 4000). It adds the FOW_SCAN_TOP (32) best-scored with their own
weights, and FOW_SCAN_KEEP (64) minus that many drawn from the rest in proportion to their weights, each
standing for an equal share of the weight of all the boards not added (scaled up for boards not valued), so
that the search boards remain a fair picture of the belief and not only its worst cases.
Board log (training data, with the true board supplied as for the what-if tests): FOW_ROOT_LOG=path appends one
line per search with features of up to 96 boards consistent with what we have seen and which of them is the
true one.
Independent searches: with FOW_ENSEMBLE=n (> 1) the worker keeps n separate search trees, each with its own
sample of boards, gives each 1/n of the move's search time, and plays the move with the most weight in their
averaged strategies summed together. One long search stops improving after about three seconds, and two long
searches of the same position choose the same move only about 65% of the time.
Final move: the solver's last pass can flip between moves many times in one search. FOW_FINAL_RULE=1 plays the
move with the most weight in the strategy averaged over the second half of the search; 2 samples a move from
that average among moves holding at least FOW_FINAL_FLOOR (0.2) of it. 0 (as submitted) plays the top move
of the last pass. Every search reports all three choices.
King watch: an attack on our king by a piece we cannot see loses the game at once if it goes unanswered, and
opponents look for such moves (in top-30 arena games one is played 21.7% of the time when available, 4.7
times as often as an average move), while the engine's values see nothing special in them. With
FOW_KING_WATCH=k (> 1) the search estimates the share s of compatible boards on which our king is under such
an attack and gives those boards together the weight k*s / (k*s + 1 - s) of the plausibility prior, however
many of them are among the search boards. FOW_KING_EXTRA=n adds up to n such boards from the belief to the
search boards so the search can see them; the total weight is unchanged by how many are added. Needs
FOW_PRIOR_LIKE > 0 to affect the weights.
Belief repair: with FOW_BELIEF_REPAIR=1, when no tracked board fits a new observation (the true board was
lost when the belief was sampled down), the tracked boards are altered to fit it instead of the belief
being declared empty: seen squares are made to match, displaced enemy men go to unseen squares, and only
boards that pass the ordinary consistency test are kept. As submitted the bot then plays its standby
moves, often for the rest of the game.
Frontier: with FOW_FRONTIER=s the search spends up to s seconds after choosing its move expanding the
opponent's replies to that move on every board consistent with what we have seen (likeliest first), so
that whichever reply was played, the resulting board can be carried into the next search with its weight.
As submitted only the replies the search happened to expand are carried.
Worst-case weighting: FOW_SELECTOR_MIX=s gives the adversary that picks the worst board for us at least a
share s of the weight in every solver pass (0 = as submitted, where it has weight only while no board is
fully entered). With FOW_PRIOR_LIKE > 0 the limit on carried boards keeps the most plausible consistent
boards instead of those with the highest reach.
Belief update: FOW_BELIEF_THREADS=n (0 = as submitted) skips opponent moves that the new observation rules
out before building the resulting board (an exact test), and with n > 1 generates and filters boards on n
threads while the main thread removes duplicates; the resulting set is the same. FOW_BELIEF_RATE=r lowers
the number of boards kept before sampling to r per second left on the clock (never below the sample size,
never above the submitted 4,000,000), so one update cannot cost more than a fixed share of the clock.
FOW_BELIEF_VERIFY=1 also runs the submitted update and stops if the two disagree (tests only).
Board weights: each carried board remembers how plausible the opponent's moves leading to it were, judged on
that board by the engine's own move values (softmax at temperature FOW_LIKE_TEMP, 0.1, mixed 10% with an
even spread; earlier moves fade with exponent FOW_LIKE_MEMORY, 0.5). FOW_PRIOR_LIKE is the share of the
prior over search boards that follows this plausibility and FOW_PRIOR_REACH the share that follows the
previous solution's reach (0.5 as submitted); the rest is even. With FOW_PRIOR_LIKE=0 nothing changes.
FOW_TRUTH_BOOST=k (what-if only) multiplies the weight of the true board's group among the search boards by k;
every search with the true board known reports that group's weight and the number of groups.
Carried boards: each search starts from the boards carried over from the previous tree. FOW_ROOTS_ON_CAP
keeps at most that many boards consistent with what we have seen (the likeliest under the previous
solution); FOW_ROOTS_OFF_CAP and FOW_ROOTS_OFF_RATIO (a multiple of the consistent boards kept, never
below 64) limit the boards we know to be impossible but the opponent may still consider. 0 = no limit,
as submitted.
Batched expansion: with FOW_EXPAND_BATCH=K each expansion worker picks up to K positions under one hold of
the tree lock, values them all with its engine while the solver is free to run, and adds them to the tree
together under its next hold. As submitted (and with K=0) a worker takes the lock three times per position
and waits out the solver's pass each time, leaving both engines idle for about half of every search.
FOW_EXPAND_BATCH_FACTOR=f sizes each batch to about f solver passes of engine work, at most K.
What-if test only, never for a release: with FOW_TRUTH_FILE naming a file that the match runner keeps
equal to the true position, the true board joins the sampled boards with probability FOW_TRUTH_SHARE
(weight FOW_TRUTH_MASS). With share 0 the search is unchanged and only reports whether the true board
was in the belief and among the sampled boards.
Engine values in the belief (fast46): the move table alone predicts an opponent move 1.51 times better than an
even spread among the moves we could not tell apart; with the engine's own value of every legal move added (four
terms: the value, how far short of the best move it falls, whether it is the best, whether it is within 0.03 of
it) that becomes 1.70 times, and from the mover's move 21 on 1.34 against 1.18 (move_policy/train_engine.py).
With FOW_ENGINE_TOP=n the belief update asks the engine for those values on the n heaviest tracked boards that
still fit the new observation (heaviest first, on both engine processes, for at most FOW_ENGINE_SECONDS, 0.8)
and weighs their children by table plus engine terms (FOW_ENGINE_TERMS, the four weights fitted on top of the
table); every other board uses the table alone. A board on which the opponent could take our king is left to
the table. The search draws its boards from these weights as before.
Deep check (fast47): with a few hundred boards and ten thousand expansions the search looks about two plies ahead
on each board (our move, a reply, a quiescence value). With FOW_DEEP_DEPTH=d (0 = off) the move it chose and the
FOW_DEEP_MOVES - 1 (default 4 - 1) other moves it valued highest are searched by the engine to depth d on the
FOW_DEEP_BOARDS (16) heaviest boards of the belief, as if both sides saw everything, on both engine processes for
at most FOW_DEEP_SECONDS (1.0). Each move's deep value is the weighted mean over the boards finished for every
candidate; the move with the best blend, (1 - FOW_DEEP_BLEND) * search value + FOW_DEEP_BLEND * deep value (0.5),
replaces the chosen one when it is ahead by FOW_DEEP_GAP (0.03) and its chance of losing the king at once over the
whole belief is no higher by 0.02. Every turn logs the deep values of the chosen and the best move.
With FOW_DEEP_SCAN=n (fast48) every legal move is first searched to FOW_DEEP_SCAN_DEPTH (4) on the FOW_DEEP_SCAN_BOARDS (8)
heaviest boards and the n best that are not candidates yet join them, so that a move the two-ply search undervalues
can still be found. From fast48 on a replacement also needs the deep values themselves to prefer it by half the gap.
Veto (fast49): in games the deep check sometimes moved a piece to a square that was safe on the few boards it looked at
and lost it on the true one, which the search's wider set of boards had allowed for. The search now keeps, for every
one of its boards, the value it holds for each of our moves (one or two plies deep), and a replacement is dropped
when, over all of those boards by prior weight, it is worse than the move it would replace by more than
FOW_DEEP_BROAD (0.01; negative = no such test), or is worse by FOW_DEEP_TAIL_DROP (0.25) or more on boards holding
more than FOW_DEEP_TAIL (1 = no such test) of the weight. Both figures are logged for every deep check.
Unpredictability (fast50): an opponent that weighs boards by how likely our moves were on them (as v10 does with
the move table, and v8 to v10 with the engine's plausibility) loses the true board when we play moves its model finds
unlikely; our own bots then play without a search and lose. With FOW_UNPREDICT=f (0 = off) the moves that hold at
least f times the largest share of the search's averaged strategy, and whose value is within FOW_UNPREDICT_SLACK
(0.02) of the chosen move's, are rated by the same public model (table, book and engine terms) on the
FOW_UNPREDICT_BOARDS (8) heaviest boards, and the least likely of them is played when it is at most
FOW_UNPREDICT_RATIO (0.7) times as likely as the chosen move and no likelier to lose the king at once.
Stealth opening (fast51): a weak arena bot beat v9 twice by opening with quiet, unusual moves out of our sight; the
boards that fitted grew past two million and the true one was dropped. With FOW_STEALTH_MOVES=n, on our first n moves
every move valued within FOW_STEALTH_SLACK (0.04) of the chosen one is open, moves the opponent would not see on the
heaviest boards are preferred, and among those the least likely under the public model is played.
That first form chose rook shuffles and king walks and lost tempi and material. With FOW_STEALTH_SETUP=1 (fast52)
only the moves of a fixed hidden set-up are open on those turns (both fianchettoes, e3 and d3, the knights to e2
and d2, a3, h3, short castling; mirrored for Black), each only while the search values it within the slack of its
own choice, and the least likely of them is played; otherwise the search's move stands.
The set-up proved too ordinary: v10's kept boards stayed close to it and it ran out of boards in 2 of 28 games (21 of
37 with the first rule). FOW_STEALTH_FRESH=1 (fast53) keeps the first rule's choice of the least likely unseen move but
lets only a man still on its starting square move (the king only to castle): every man develops once, to an odd
square, and nothing shuffles.
King check by board count (fast54): the king check reads a move's chance of losing the king from the weighted belief.
In our arena games against the top ten that chance came to 7.7 lost kings where 18 were lost (12.3 with engine values
and doubled terms); the larger of it and the plain share of compatible boards came to 17.4. FOW_KING_COUNT=c takes the
larger of the weight share and c times the plain share (kingRiskCount logs the plain share).
Self-made king risk (fast55): a stricter king check that charged every move for its chance of losing the king
(FOW_KING_COUNT=1 with FOW_KING_AVERSION=1) halved walk-ins in replay and lost in games (39.4% of 85 against the same
build without it): the king fled chances it had not created, took a quarter more steps and the bot made half the unseen
attacks. FOW_KING_SELF=s charges s per unit only for what a move adds over leaving the king where it is (the median
chance among the moves that do not move the king), which is what a king step or a line-opening move adds, and lets the
check replace a move that adds at least FOW_KING_GAP when a safer move then reads better.
Priced choice at the root (fast56, from Greek Gift's talk of 2026-12-03): the search lets the opponent decide which
of its information sets we are really in. Obscuro's rule, which this worker inherits, gives it a free choice
(resolve / maxmargin against an estimated alternative value); plain expectation gives it none. FOW_GADGET_KL=l
lets it move weight away from the belief at a price of l per nat: an information set's reach is its prior times
exp(-(our value there - the lowest) / l), with our value averaged over the solver's passes so far (later passes
count more). Greek Gift report -115 Elo for the free choice and -66 for plain expectation against l = 0.15, and
15% draws under the free choice against 6%.
Layer: FOW_LAYER=1 with FOW_LAYER_KING, FOW_LAYER_ATTACK, FOW_LAYER_HANG, FOW_LAYER_GAP,
FOW_LAYER_EXPOSE, FOW_LAYER_SEE with FOW_LAYER_SEE_TURNS, and FOW_LAYER_HIDE with FOW_LAYER_HIDE_TURNS.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EDITS = {
    'native/search.hpp': [
        ('            recall.prune(active,std::min(hard_deadline-.02,now()+.05));',
         '            // 50 ms as submitted for searches of about a second; a tenth of the extra time beyond that.\n'
         '            recall.prune(active,std::min(hard_deadline-.02,now()+std::max(.05,.1*(hard_deadline-now()-1.))));'),
        ('        for(auto& r:roots)expand(r.node,*evaluators[0]);\n        actual=infos.at({me,history});',
         '        building=true;\n'
         '        try{\n'
         '            if(evaluators.size()>1&&roots.size()>=64){\n'
         '                // Many boards to value before the search starts: share them between the engines.\n'
         '                std::atomic<size_t> next_root{0};std::exception_ptr failure;std::mutex failure_mutex;\n'
         '                std::vector<std::thread> pool;\n'
         '                for(auto& e:evaluators){\n'
         '                    auto engine=e.get();\n'
         '                    pool.emplace_back([&,engine](){\n'
         '                        try{for(size_t i;(i=next_root.fetch_add(1))<roots.size();)expand(roots[i].node,*engine);}\n'
         '                        catch(...){std::lock_guard<std::mutex> hold(failure_mutex);if(!failure)failure=std::current_exception();next_root=roots.size();}\n'
         '                    });\n'
         '                }\n'
         '                for(auto& worker:pool)worker.join();\n'
         '                if(failure)std::rethrow_exception(failure);\n'
         '            }else for(auto& r:roots)expand(r.node,*evaluators[0]);\n'
         '        }catch(...){building=false;throw;}\n'
         '        building=false;\n'
         '        actual=infos.at({me,history});'),
        ('    size_t carried=0,outside_actual=0,fresh_roots=0;',
         '    size_t carried=0,outside_actual=0,fresh_roots=0;\n'
         '    // What-if test: the match runner may tell the search the true board (see prepare.py).\n'
         '    std::string truth_file;double truth_share=0.,truth_mass=1.;\n'
         '    bool truth_known=false,truth_in_belief=false,truth_sampled=false,truth_added=false;'),
        ('            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;next.push_back(std::move(root));\n'
         '        }\n',
         '            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;next.push_back(std::move(root));\n'
         '        }\n'
         '        truth_known=truth_in_belief=truth_sampled=truth_added=false;\n'
         '        if(!truth_file.empty()){\n'
         '            std::ifstream in(truth_file);std::string fen;\n'
         '            if(std::getline(in,fen)&&!fen.empty()){\n'
         '                const State wanted=from_fen(fen);State truth=wanted;\n'
         '                auto same=[&](const State& s){return s.pieces==wanted.pieces&&s.colors==wanted.colors&&s.turn==wanted.turn;};\n'
         '                if(truth.turn==me){\n'
         '                    truth_known=true;\n'
         '                    // The referee\'s FEN and our boards differ in bookkeeping (en passant square, counters),\n'
         '                    // so match on the men and take our own copy of the board when we have one.\n'
         '                    for(size_t i=0;i<belief.states.size();i++){\n'
         '                        if((i&4095)==0)check_time(hard_deadline);\n'
         '                        if(same(belief.states[i])){\n'
         '                            if(!truth_in_belief||belief.states[i].rights==wanted.rights)truth=belief.states[i];\n'
         '                            truth_in_belief=true;if(belief.states[i].rights==wanted.rights)break;\n'
         '                        }\n'
         '                    }\n'
         '                    for(auto& r:next)if(r.node->histories[me]==history&&same(r.node->board)){truth_sampled=true;break;}\n'
         '                    if(!truth_sampled&&truth_share>0.&&std::generate_canonical<double,53>(rng)<truth_share){\n'
         '                        std::array<Hist,2> h{};\n'
         '                        h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(truth));\n'
         '                        Root root(leaf(truth,h));root.fresh=true;root.sampling_mass=truth_mass;next.push_back(std::move(root));\n'
         '                        truth_added=true;fresh_roots++;\n'
         '                    }\n'
         '                }\n'
         '            }\n'
         '        }\n'),
        ('        m.set("sampleCandidates",sample_candidates); m.set("tacticalSwaps",sample_swaps);',
         '        m.set("sampleCandidates",sample_candidates); m.set("tacticalSwaps",sample_swaps);\n'
         '        if(truth_known){m.flag("truthInBelief",truth_in_belief);m.flag("truthSampled",truth_sampled);m.flag("truthAdded",truth_added);}'),
        ('    double previous_value=infinity,hard_deadline=infinity,pmax=0.;',
         '    double previous_value=infinity,hard_deadline=infinity,pmax=0.;\n'
         '    std::vector<Move> root_actions;Vec root_values;size_t root_choice=0;'),
        ('    std::atomic<bool> stop{false};\npublic:',
         '    std::atomic<bool> stop{false};\n'
         '    // Expansion workers announce that they want the tree lock so the solver can step aside.\n'
         '    mutable std::atomic<int> waiting{0};\n'
         '    struct Turn {\n'
         '        const Search& search;\n'
         '        explicit Turn(const Search& s):search(s){search.waiting.fetch_add(1);search.mutex.lock();search.waiting.fetch_sub(1);}\n'
         '        ~Turn(){search.mutex.unlock();}\n'
         '    };\n'
         'public:\n'
         '    // Seconds the solver stays off the tree after each pass, as a multiple of that pass (0 = as submitted).\n'
         '    double expand_pause=0.,last_pass_seconds=0.;\n'
         '    // Longer searches. expand_pause_cap bounds the stay-off time after a pass (the first release\n'
         '    // capped it at 5 ms, which let the solver crowd the workers out again once a pass took longer).\n'
         '    // solve_tail is the last share of a search spent solving only. adaptive_base > 0 lets a search\n'
         '    // end early once the preferred move has been unchanged for adaptive_hold of the time so far.\n'
         '    double expand_pause_cap=.005,solve_tail=0.,adaptive_base=0.,adaptive_hold=.4;\n'
         '    std::atomic<bool> growing{true};\n'
         '    bool stopped_early=false,budget_from_start=false,hold_choice=false;'),
        ('                    try{iteration();}catch(const Deadline&){break;}\n                    completed++;record_support();',
         '                    {double pass_start=now();\n'
         '                     try{iteration();}catch(const Deadline&){break;}\n'
         '                     last_pass_seconds=now()-pass_start;}\n'
         '                    completed++;record_support();'),
        ('                }else std::this_thread::yield();',
         '                }else if(expand_pause>0.&&growing.load(std::memory_order_relaxed)){\n'
         '                    // Submitted v7 re-takes the lock at once, so its two expansion workers get about 40\n'
         '                    // attempts a second between them. Wait while a worker is queued, then stay out a while.\n'
         '                    double until=now()+std::min(expand_pause_cap,std::max(.0001,expand_pause*last_pass_seconds));\n'
         '                    do{std::this_thread::sleep_for(std::chrono::microseconds(40));}\n'
         '                    while((waiting.load()>0||now()<until)&&now()<loop_end&&!stop);\n'
         '                }else std::this_thread::yield();'),
        ('struct Node {\n    State board;',
         'struct Node {\n'
         '    // Live nodes across the whole tree, so growth can stop before memory runs out.\n'
         '    static inline std::atomic<size_t> live{0};\n'
         '    Node(){live.fetch_add(1,std::memory_order_relaxed);}\n'
         '    ~Node(){live.fetch_sub(1,std::memory_order_relaxed);}\n'
         '    State board;'),
        ('    double expand_pause=0.,last_pass_seconds=0.;',
         '    double expand_pause=0.,last_pass_seconds=0.;\n'
         '    // Memory guard. Most memory is the table of remembered observation histories (millions of\n'
         '    // entries in a long game) plus the tree. Expansion stops for the rest of a search once their\n'
         '    // combined count reaches max_nodes or the process resident size reaches max_rss_mib.\n'
         '    size_t max_nodes=0,max_rss_mib=0;\n'
         '    std::atomic<bool> full{false};\n'
         '    // True while the sampled boards themselves are being expanded: those are never refused.\n'
         '    bool building=false;\n'
         '    static size_t resident_mib(){\n'
         '        std::ifstream statm("/proc/self/statm");size_t total=0,resident=0;statm>>total>>resident;\n'
         '        return resident*size_t(sysconf(_SC_PAGESIZE))/(size_t(1)<<20);\n'
         '    }'),
        ('            if(node->terminal||!node->children.empty()||node->expanding)return false;\n            node->expanding=true;',
         '            if(node->terminal||!node->children.empty()||node->expanding)return false;\n'
         '            if(!building&&full.load(std::memory_order_relaxed))return false;\n'
         '            if(!building&&((max_nodes&&recall.links.size()+Node::live.load(std::memory_order_relaxed)>=max_nodes)||\n'
         '               (max_rss_mib&&(expansions&127)==0&&resident_mib()>=max_rss_mib))){full=true;return false;}\n'
         '            node->expanding=true;'),
        ('        m.set("recallEntries",recall.links.size());',
         '        m.set("recallEntries",recall.links.size());m.set("treeNodes",Node::live.load());\n'
         '        m.flag("growthStopped",full.load());m.set("residentMiB",resident_mib());m.flag("stoppedEarly",stopped_early);\n'
         '        m.set("topChanges",top_changes);m.set("topStableAt",top_since-constructed);m.set("loopSeconds",now()-constructed);\n'
         '        m.flag("heldDiffers",held_differs);'),
        ('        construct(belief,history);phase="solve";double constructed=now();step=0;stop=false;worker_error=nullptr;',
         '        construct(belief,history);phase="solve";double constructed=now();step=0;stop=false;worker_error=nullptr;full=false;\n'
         '        growing=true;stopped_early=false;size_t top_action=SIZE_MAX,top_changes=0;double top_since=constructed;\n'
         '        Vec held;double held_from=constructed,held_mark=constructed;\n'
         '        // With budget_from_start the allowance covers set-up as well, keeping at least 40% for the search.\n'
         '        if(budget_from_start&&!rounds)seconds=std::max(.4*seconds,seconds-(constructed-start));'),
        ('    void expand_once(Evaluator& evaluator,RNG& random,std::optional<bool> explorer={}) {',
         '    void expand_once(Evaluator& evaluator,RNG& random,std::optional<bool> explorer={}) {\n'
         '        if(full.load(std::memory_order_relaxed)){\n'
         '            std::this_thread::sleep_for(std::chrono::microseconds(500));return;\n'
         '        }'),
        ('struct Recall {\n    std::map<std::pair<Hist,std::string>,Hist> links;\n    Hist next=1;\n    Hist append(Hist parent,const std::string& event) {\n        auto key=std::make_pair(parent,event);\n        auto [it,inserted]=links.emplace(key,next);\n        if(inserted)next++;\n        return it->second;\n    }\n    void prune(const std::vector<Hist>& active,double deadline=infinity) {\n        // Preserve complete ancestor chains, including the intermediate own\n        // action before each observation. IDs are never reused after collection.\n        std::unordered_map<Hist,Hist> parents;parents.reserve(links.size());\n        uint64_t work=0;\n        for(auto& [key,id]:links){\n            if((++work&1023)==0&&now()>=deadline)return;\n            parents.emplace(id,key.first);\n        }\n        std::unordered_set<Hist> keep;\n        for(Hist id:active)while(id&&keep.insert(id).second){\n            if((++work&1023)==0&&now()>=deadline)return;\n            id=parents.at(id);\n        }\n        for(auto it=links.begin();it!=links.end();){\n            if((++work&1023)==0&&now()>=deadline)return;\n            if(!keep.count(it->second))it=links.erase(it);else ++it;\n        }\n    }\n};\n',
         'struct Recall {\n    // Histories are interned by parent id and a 64-bit hash of the event text. Submitted v7 keyed a\n    // std::map by the text itself, about 200 bytes an entry with a string comparison per level, and\n    // its prune could not finish inside its 50 ms allowance once the table held millions of entries,\n    // so the table only grew. Parents are kept in a vector indexed by id; ids are never reused.\n    struct Key {\n        Hist parent;uint64_t event;\n        bool operator==(const Key& other) const {return parent==other.parent&&event==other.event;}\n    };\n    struct KeyHash {\n        size_t operator()(const Key& key) const {\n            uint64_t x=uint64_t(key.parent)*0x9e3779b97f4a7c15ULL^key.event;\n            x^=x>>32;x*=0xd6e8feb86659fd93ULL;x^=x>>32;return size_t(x);\n        }\n    };\n    std::unordered_map<Key,Hist,KeyHash> links;\n    std::vector<Hist> parents{Hist(0)};\n    Hist next=1;\n    static uint64_t digest(const std::string& text) {\n        uint64_t hash=1469598103934665603ULL;\n        for(unsigned char c:text){hash^=c;hash*=1099511628211ULL;}\n        return hash;\n    }\n    Hist append(Hist parent,const std::string& event) {\n        auto [it,inserted]=links.emplace(Key{parent,digest(event)},next);\n        if(inserted){parents.push_back(parent);next++;}\n        return it->second;\n    }\n    void prune(const std::vector<Hist>& active,double deadline=infinity) {\n        // Preserve complete ancestor chains, including the intermediate own\n        // action before each observation.\n        uint64_t work=0;\n        // One bit per id ever issued: marking a million live histories takes a few milliseconds,\n        // where a hash set took most of the allowance and the table was then left to grow.\n        std::vector<bool> keep(size_t(next),false);\n        for(Hist id:active)while(id&&!keep[size_t(id)]){\n            if((++work&4095)==0&&now()>=deadline)return;\n            keep[size_t(id)]=true;id=parents.at(size_t(id));\n        }\n        for(auto it=links.begin();it!=links.end();){\n            if((++work&1023)==0&&now()>=deadline)return;\n            if(!keep[size_t(it->second)])it=links.erase(it);else ++it;\n        }\n    }\n};\n'),
        ('            list=actions(node->board);\n            // Interning histories is also protected; no mutable recall state',
         '            list=actions(node->board);\n            // Build the children\'s boards and observation texts before taking the lock; only the\n            // interning and node creation below need it.\n            std::vector<std::array<std::string,3>> events;events.reserve(list.size());boards.reserve(list.size());\n            for(auto move:list){\n                State board=::apply(node->board,move);\n                events.push_back({"a:"+uci(move),"o:"+observation(board,false),"o:"+observation(board,true)});\n                boards.push_back(board);\n            }\n            // Interning histories is also protected; no mutable recall state'),
        ('                for(auto move:list){\n                    State board=::apply(node->board,move);auto histories=node->histories;\n                    histories[node->board.turn]=recall.append(histories[node->board.turn],"a:"+uci(move));\n                    for(bool side:{false,true})histories[side]=recall.append(histories[side],"o:"+observation(board,side));\n                    children.push_back(leaf(board,histories,node->trail));boards.push_back(board);',
         '                for(size_t child_index=0;child_index<list.size();child_index++){\n                    const State& board=boards[child_index];auto histories=node->histories;\n                    histories[node->board.turn]=recall.append(histories[node->board.turn],events[child_index][0]);\n                    for(bool side:{false,true})histories[side]=recall.append(histories[side],events[child_index][side?2:1]);\n                    children.push_back(leaf(board,histories,node->trail));'),
        ('            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal)children[i]->value=values[i]*(me?1:-1);',
         '            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal){\n'
         '                double leaf=values[i]*(me?1:-1);\n'
         '                if(leaf_see!=0.||leaf_hide!=0.){\n'
         '                    // Information terms inside the search: squares we see minus squares the opponent sees,\n'
         '                    // and our pieces the opponent sees. The engine value is perfect-information.\n'
         '                    U mine=::visible(boards[i],me),theirs=::visible(boards[i],!me);\n'
         '                    leaf+=leaf_see*(__builtin_popcountll(mine)-__builtin_popcountll(theirs))\n'
         '                         -leaf_hide*__builtin_popcountll(theirs&boards[i].colors[me]);\n'
         '                    leaf=std::max(-.999,std::min(.999,leaf));\n'
         '                }\n'
         '                children[i]->value=leaf;\n'
         '            }'),
        ('    size_t max_nodes=0,max_rss_mib=0;',
         '    size_t max_nodes=0,max_rss_mib=0;\n'
         '    double leaf_see=0.,leaf_hide=0.;   // per-square and per-piece information terms added to leaf values'),
        ('                        try{while(!stop&&now()<loop_end){',
         '                        try{while(!stop&&growing.load(std::memory_order_relaxed)){'),
        ('                    completed++;record_support();\n                }\n                if(workers.empty()){',
         '                    completed++;record_support();\n'
         '                    if(!rounds){\n'
         '                        double t=now(),elapsed=t-constructed;\n'
         '                        // Grow first, then solve: the last share of the search only refines the strategy.\n'
         '                        if(growing&&t>=loop_end-solve_tail*seconds)growing=false;\n'
         '                        {\n'
         '                            // When did the preferred move last change? Reported for every search.\n'
         '                            auto& policy=actual->rm.strategy;\n'
         '                            size_t top=size_t(std::max_element(policy.begin(),policy.end())-policy.begin());\n'
         '                            if(top!=top_action){if(top_action!=SIZE_MAX)top_changes++;top_action=top;top_since=t;}\n'
         '                            // Time each move spends as the preferred move over the second half of the search.\n'
         '                            if(held.size()!=policy.size()){held.assign(policy.size(),0.);held_from=t;}\n'
         '                            if(elapsed>=.5*(loop_end-constructed)){held[top]+=t-std::max(held_from,held_mark);}\n'
         '                            held_mark=t;\n'
         '                            // Think until stable: stop growing once the preferred move has held long enough.\n'
         '                            if(adaptive_base>0.&&growing&&elapsed>=adaptive_base&&t-top_since>=adaptive_hold*elapsed){\n'
         '                                growing=false;stopped_early=true;loop_end=std::min(loop_end,t+solve_tail*elapsed);\n'
         '                            }\n'
         '                        }\n'
         '                    }\n'
         '                }\n'
         '                if(workers.empty()){'),
        ('phase="settle";double settle_end=std::min(now()+seconds*.1,deadline);',
         'phase="settle";double settle_end=std::min(now()+std::min(seconds,now()-constructed)*.1,deadline);'),
        ('        size_t choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());',
         '        size_t choice=pmax==0.?draw(played,rng):size_t(std::max_element(played.begin(),played.end())-played.begin());\n'
         '        // The last iterate can flip between moves many times in one search. Optionally play the move\n'
         '        // that was preferred for the longest over the second half instead of the one on top at the end.\n'
         '        size_t longest=choice;bool held_differs=false;\n'
         '        if(pmax!=0.&&held.size()==played.size()&&*std::max_element(held.begin(),held.end())>0.){\n'
         '            longest=size_t(std::max_element(held.begin(),held.end())-held.begin());held_differs=longest!=choice;\n'
         '            if(hold_choice)choice=longest;\n'
         '        }'),
        ('m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};',
         'root_actions=actual->actions;root_values=actual->utilities;root_choice=choice;\n'
         '        m.fields["strategy"]=strategy.json();return {actual->actions.at(choice),m};'),
            ('        std::unordered_set<Hist> keys;\n'
         '        for(auto& r:candidates)if(r.node->histories[me]==actual_history)keys.insert(r.node->histories[!me]);\n'
         '        std::vector<Root> kept;\n'
         '        for(auto& r:candidates)if(keys.count(r.node->histories[!me]))kept.push_back(std::move(r));\n'
         '        return kept;',
         '        dropped_on=dropped_off=0;\n'
         '        // Likelihood of a carried board under the previous solution: our reach times the opponent\'s.\n'
         '        auto weight=[](const Root& r){return r.counter_reach*r.opponent_reach;};\n'
         '        auto keep_best=[&](std::vector<Root>& list,bool on_path,size_t limit){\n'
         '            std::vector<size_t> chosen;\n'
         '            for(size_t i=0;i<list.size();i++)if((list[i].node->histories[me]==actual_history)==on_path)chosen.push_back(i);\n'
         '            if(chosen.size()<=limit)return size_t(0);\n'
         '            std::nth_element(chosen.begin(),chosen.begin()+limit,chosen.end(),\n'
         '                             [&](size_t a,size_t b){return weight(list[a])>weight(list[b]);});\n'
         '            std::vector<bool> drop(list.size(),false);\n'
         '            for(size_t k=limit;k<chosen.size();k++)drop[chosen[k]]=true;\n'
         '            std::vector<Root> rest;rest.reserve(list.size()-(chosen.size()-limit));\n'
         '            for(size_t i=0;i<list.size();i++)if(!drop[i])rest.push_back(std::move(list[i]));\n'
         '            list=std::move(rest);return chosen.size()-limit;\n'
         '        };\n'
         '        if(roots_on_cap)dropped_on=keep_best(candidates,true,roots_on_cap);\n'
         '        std::unordered_set<Hist> keys;\n'
         '        for(auto& r:candidates)if(r.node->histories[me]==actual_history)keys.insert(r.node->histories[!me]);\n'
         '        std::vector<Root> kept;\n'
         '        for(auto& r:candidates)if(keys.count(r.node->histories[!me]))kept.push_back(std::move(r));\n'
         '        if(roots_off_cap||roots_off_ratio>0.){\n'
         '            size_t on_count=0;for(auto& r:kept)if(r.node->histories[me]==actual_history)on_count++;\n'
         '            size_t limit=roots_off_cap?roots_off_cap:SIZE_MAX;\n'
         '            if(roots_off_ratio>0.)limit=std::min(limit,std::max(size_t(64),size_t(roots_off_ratio*on_count)));\n'
         '            dropped_off=keep_best(kept,false,limit);\n'
         '        }\n'
         '        return kept;'),
        ('    std::string truth_file;double truth_share=0.,truth_mass=1.;\n',
         '    std::string truth_file;double truth_share=0.,truth_mass=1.;\n'
         '    // Limits on boards carried over from the previous tree (0 = none, as submitted).\n'
         '    size_t roots_on_cap=0,roots_off_cap=0,dropped_on=0,dropped_off=0;double roots_off_ratio=0.;\n'),
        ('        if(truth_known){m.flag("truthInBelief",truth_in_belief);',
         '        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);\n'
         '        if(truth_known){m.flag("truthInBelief",truth_in_belief);'),
            # Timing counters (reported per search): where the expansion workers' and the solver's time goes.
        ('    mutable std::atomic<int> waiting{0};\n',
         '    mutable std::atomic<int> waiting{0};\n'
         '    mutable std::atomic<uint64_t> ns_lock{0},ns_engine{0},ns_build{0},ns_intern{0},ns_publish{0},ns_walk{0},fresh_hits{0},busy_hits{0};\n'
         '    double pass_total=0.,pause_total=0.;\n'
         '    static uint64_t nanos(double seconds){return uint64_t(std::max(0.,seconds)*1e9);}\n'),
        ('explicit Turn(const Search& s):search(s){search.waiting.fetch_add(1);search.mutex.lock();search.waiting.fetch_sub(1);}',
         'explicit Turn(const Search& s):search(s){\n'
         '            double asked=now();search.waiting.fetch_add(1);search.mutex.lock();search.waiting.fetch_sub(1);\n'
         '            search.ns_lock.fetch_add(nanos(now()-asked),std::memory_order_relaxed);\n'
         '        }'),
        ('            list=actions(node->board);\n',
         '            double t0=now(),t1=0.;\n'
         '            list=actions(node->board);\n'),
        ('            {\n                std::lock_guard<std::mutex> guard(mutex);\n                for(size_t child_index=0;child_index<list.size();child_index++){',
         '            ns_build.fetch_add(nanos(now()-t0),std::memory_order_relaxed);\n'
         '            {\n                std::lock_guard<std::mutex> guard(mutex);t1=now();\n                for(size_t child_index=0;child_index<list.size();child_index++){'),
        ('            auto values=evaluator.children(node->board,list,boards,hard_deadline);\n',
         '            double t2=now();ns_intern.fetch_add(nanos(t2-t1),std::memory_order_relaxed);\n'
         '            auto values=evaluator.children(node->board,list,boards,hard_deadline);\n'
         '            ns_engine.fetch_add(nanos(now()-t2),std::memory_order_relaxed);\n'),
        ('            std::lock_guard<std::mutex> guard(mutex);\n            Identity id{node->board.turn,node->histories[node->board.turn]};',
         '            std::lock_guard<std::mutex> guard(mutex);double t3=now();\n            Identity id{node->board.turn,node->histories[node->board.turn]};'),
        ('node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;return true;',
         'node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;\n'
         '            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;'),
        ('            std::lock_guard<std::mutex> guard(mutex);\n            auto attempt=step++;',
         '            std::lock_guard<std::mutex> guard(mutex);double walk_start=now();\n            auto attempt=step++;'),
        ('                if(node->fresh)return;',
         '                if(node->fresh){fresh_hits.fetch_add(1,std::memory_order_relaxed);ns_walk.fetch_add(nanos(now()-walk_start),std::memory_order_relaxed);return;}'),
        ('            if(node->terminal||node->expanding)return;\n        }\n        if(expand(node,evaluator)&&biased){',
         '            ns_walk.fetch_add(nanos(now()-walk_start),std::memory_order_relaxed);\n'
         '            if(node->terminal||node->expanding){busy_hits.fetch_add(1,std::memory_order_relaxed);return;}\n        }\n        if(expand(node,evaluator)&&biased){'),
        ('                     last_pass_seconds=now()-pass_start;}',
         '                     last_pass_seconds=now()-pass_start;pass_total+=last_pass_seconds;}'),
        ('                    double until=now()+std::min(expand_pause_cap,std::max(.0001,expand_pause*last_pass_seconds));\n'
         '                    do{std::this_thread::sleep_for(std::chrono::microseconds(40));}\n'
         '                    while((waiting.load()>0||now()<until)&&now()<loop_end&&!stop);',
         '                    double pause_start=now(),until=pause_start+std::min(expand_pause_cap,std::max(.0001,expand_pause*last_pass_seconds));\n'
         '                    do{std::this_thread::sleep_for(std::chrono::microseconds(40));}\n'
         '                    while((waiting.load()>0||now()<until)&&now()<loop_end&&!stop);\n'
         '                    pause_total+=now()-pause_start;'),
        ('        construct(belief,history);phase="solve";double constructed=now();',
         '        construct(belief,history);phase="solve";double constructed=now();\n'
         '        const uint64_t root_expansions=expansions-be;\n'
         '        for(auto* counter:{&ns_lock,&ns_engine,&ns_build,&ns_intern,&ns_publish,&ns_walk,&fresh_hits,&busy_hits})counter->store(0);\n'
         '        pass_total=pause_total=0.;'),
        ('        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);\n',
         '        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);\n'
         '        m.set("rootExpansions",root_expansions);m.set("loopExpansions",expansions-be-root_expansions);\n'
         '        m.set("workerLockWait",ns_lock.load()*1e-9);m.set("workerEngine",ns_engine.load()*1e-9);\n'
         '        m.set("workerBuild",ns_build.load()*1e-9);m.set("workerIntern",ns_intern.load()*1e-9);\n'
         '        m.set("workerPublish",ns_publish.load()*1e-9);m.set("workerWalk",ns_walk.load()*1e-9);\n'
         '        m.set("freshHits",fresh_hits.load());m.set("busyHits",busy_hits.load());\n'
         '        m.set("solverPassSeconds",pass_total);m.set("solverPauseSeconds",pause_total);\n'),
            # Batched expansion.
        ('    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,\n',
         '    // Batched expansion (see prepare.py). Settings and counters.\n'
         '    size_t batch_limit=0;double batch_factor=0.;\n'
         '    std::atomic<uint64_t> batch_count{0},batch_valued{0};\n'
         '    struct Pending {\n'
         '        NodePtr node;std::vector<Move> list;std::vector<State> boards;\n'
         '        std::vector<std::array<std::string,3>> events;Vec values;bool valued=false;\n'
         '    };\n'
         '    // Caller holds the tree lock. One walk from a sampled board to a position worth expanding, or nothing.\n'
         '    NodePtr pick_leaf(RNG& random,bool exploring,const Vec& reaches) {\n'
         '        step++;\n'
         '        Vec distribution=exploring==me?reaches:selector->exploration(&reaches);\n'
         '        size_t gi=draw(distribution,random);selector->visit(gi);\n'
         '        auto& g=groups[gi];NodePtr node=g.roots[draw(g.chance,random)].node;\n'
         '        while(!node->children.empty()){\n'
         '            if(node->fresh){fresh_hits.fetch_add(1,std::memory_order_relaxed);return nullptr;}\n'
         '            auto& info=*node->info;\n'
         '            distribution=info.player==exploring?info.exploration():info.rm.strategy;\n'
         '            size_t action=draw(distribution,random);info.visit(action);node=node->children[action];\n'
         '        }\n'
         '        if(node->terminal||node->expanding){busy_hits.fetch_add(1,std::memory_order_relaxed);return nullptr;}\n'
         '        return node;\n'
         '    }\n'
         '    // Caller holds the tree lock. Adds the valued positions to the tree; the others stay in the batch.\n'
         '    void publish(std::vector<Pending>& batch) {\n'
         '        std::vector<Pending> waiting_items;\n'
         '        for(auto& item:batch){\n'
         '            auto& node=item.node;\n'
         '            if(!item.valued){waiting_items.push_back(std::move(item));continue;}\n'
         '            if(item.list.empty()){node->expanding=false;continue;}\n'
         '            std::vector<NodePtr> children;children.reserve(item.list.size());\n'
         '            for(size_t i=0;i<item.list.size();i++){\n'
         '                auto histories=node->histories;\n'
         '                histories[node->board.turn]=recall.append(histories[node->board.turn],item.events[i][0]);\n'
         '                for(bool side:{false,true})histories[side]=recall.append(histories[side],item.events[i][side?2:1]);\n'
         '                children.push_back(leaf(item.boards[i],histories,node->trail));\n'
         '            }\n'
         '            for(size_t i=0;i<children.size();i++)if(!children[i]->terminal){\n'
         '                double worth=item.values[i]*(me?1:-1);\n'
         '                if(leaf_see!=0.||leaf_hide!=0.){\n'
         '                    U mine=::visible(item.boards[i],me),theirs=::visible(item.boards[i],!me);\n'
         '                    worth+=leaf_see*(__builtin_popcountll(mine)-__builtin_popcountll(theirs))\n'
         '                          -leaf_hide*__builtin_popcountll(theirs&item.boards[i].colors[me]);\n'
         '                    worth=std::max(-.999,std::min(.999,worth));\n'
         '                }\n'
         '                children[i]->value=worth;\n'
         '            }\n'
         '            Identity id{node->board.turn,node->histories[node->board.turn]};\n'
         '            auto entry=infos.find(id);double sign=node->board.turn==me?1.:-1.;\n'
         '            size_t best=0;\n'
         '            for(size_t i=1;i<children.size();i++)if(sign*children[i]->value>sign*children[best]->value)best=i;\n'
         '            if(entry==infos.end()){\n'
         '                auto info=std::make_shared<Info>(id,item.list);info->rm=PRM(item.list.size(),int(best));\n'
         '                entry=infos.emplace(id,std::move(info)).first;\n'
         '            }else{\n'
         '                auto& old=entry->second->actions;\n'
         '                if(old.size()!=item.list.size())throw std::runtime_error("Inconsistent infoset actions");\n'
         '                for(size_t i=0;i<old.size();i++)if(uci(old[i])!=uci(item.list[i]))throw std::runtime_error("Inconsistent infoset actions");\n'
         '            }\n'
         '            node->info=entry->second;node->value=children[best]->value;\n'
         '            node->fresh=true;node->children=std::move(children);node->expanding=false;expansions++;\n'
         '        }\n'
         '        batch=std::move(waiting_items);\n'
         '    }\n'
         "    // One expansion worker's whole loop in batched mode. The worker keeps a buffer of picked positions.\n"
         '    // It must have the lock only when the buffer has nothing left to value; otherwise it hands over\n'
         '    // finished positions and refills the buffer whenever the lock happens to be free.\n'
         '    void expand_many(Evaluator& evaluator,RNG& random,std::array<uint64_t,2>& attempts) {\n'
         '        std::vector<Pending> batch;bool exploring=me;size_t next=0,ready=0;\n'
         '        std::unique_lock<std::mutex> hold(mutex,std::defer_lock);\n'
         '        try{\n'
         '            while(!stop&&growing.load(std::memory_order_relaxed)){\n'
         '                check_time(hard_deadline);\n'
         '                if(next>=batch.size()){\n'
         '                    double asked=now();waiting.fetch_add(1);hold.lock();waiting.fetch_sub(1);\n'
         '                    ns_lock.fetch_add(nanos(now()-asked),std::memory_order_relaxed);\n'
         '                }else if(ready>=std::max(size_t(2),batch_limit/4))hold.try_lock();\n'
         '                if(hold.owns_lock()){\n'
         '                    double held=now();\n'
         '                    publish(batch);next=0;ready=0;\n'
         '                    bool closed=full.load(std::memory_order_relaxed);\n'
         '                    if(!closed&&((max_nodes&&recall.links.size()+Node::live.load(std::memory_order_relaxed)>=max_nodes)||\n'
         '                                 (max_rss_mib&&resident_mib()>=max_rss_mib))){full=true;closed=true;}\n'
         '                    if(!closed){\n'
         '                        size_t want=batch_limit;\n'
         '                        if(batch_factor>0.){\n'
         '                            uint64_t done=batch_valued.load(std::memory_order_relaxed);\n'
         '                            double each=done>20?ns_engine.load(std::memory_order_relaxed)*1e-9/done:4e-4;\n'
         '                            want=std::max(size_t(2),std::min(batch_limit,size_t(batch_factor*last_pass_seconds/each)+1));\n'
         '                        }\n'
         '                        Vec reaches;for(auto& g:groups)reaches.push_back(g.reach);\n'
         '                        reaches=normalized(std::move(reaches));\n'
         '                        size_t before=batch.size();\n'
         '                        for(size_t tries=0;tries<2*want&&batch.size()<want;tries++){\n'
         '                            attempts[exploring==me?0:1]++;\n'
         '                            if(auto node=pick_leaf(random,exploring,reaches)){\n'
         '                                node->expanding=true;batch.emplace_back();batch.back().node=std::move(node);\n'
         '                            }\n'
         '                            exploring=!exploring;\n'
         '                        }\n'
         '                        if(batch.size()>before)batch_count.fetch_add(1,std::memory_order_relaxed);\n'
         '                    }\n'
         '                    ns_publish.fetch_add(nanos(now()-held),std::memory_order_relaxed);\n'
         '                    hold.unlock();\n'
         '                }\n'
         '                if(next>=batch.size()){std::this_thread::sleep_for(std::chrono::microseconds(200));continue;}\n'
         '                auto& item=batch[next++];\n'
         '                double t0=now();\n'
         '                item.list=actions(item.node->board);\n'
         '                item.events.reserve(item.list.size());item.boards.reserve(item.list.size());\n'
         '                for(auto move:item.list){\n'
         '                    State board=::apply(item.node->board,move);\n'
         '                    item.events.push_back({"a:"+uci(move),"o:"+observation(board,false),"o:"+observation(board,true)});\n'
         '                    item.boards.push_back(board);\n'
         '                }\n'
         '                double t1=now();ns_build.fetch_add(nanos(t1-t0),std::memory_order_relaxed);\n'
         '                item.values=evaluator.children(item.node->board,item.list,item.boards,hard_deadline);\n'
         '                ns_engine.fetch_add(nanos(now()-t1),std::memory_order_relaxed);\n'
         '                item.valued=true;ready++;batch_valued.fetch_add(1,std::memory_order_relaxed);\n'
         '            }\n'
         '            hold.lock();publish(batch);\n'
         '            for(auto& item:batch)item.node->expanding=false;\n'
         '            hold.unlock();\n'
         '        }catch(...){\n'
         '            if(!hold.owns_lock())hold.lock();\n'
         '            for(auto& item:batch)item.node->expanding=false;\n'
         '            hold.unlock();throw;\n'
         '        }\n'
         '    }\n'
         '    std::pair<Move,Metrics> solve(const Pool& belief,Hist history,double seconds=1.,int rounds=0,\n'),
        ('                            if(paper_v2){\n                                worker_attempts[worker][exploring==me?0:1]++;',
         '                            if(batch_limit>0&&paper_v2&&!threat_search){\n'
         '                                expand_many(*engine,random,worker_attempts[worker]);\n'
         '                            }else if(paper_v2){\n                                worker_attempts[worker][exploring==me?0:1]++;'),
        ('        for(auto* counter:{&ns_lock,&ns_engine,&ns_build,&ns_intern,&ns_publish,&ns_walk,&fresh_hits,&busy_hits})counter->store(0);',
         '        for(auto* counter:{&ns_lock,&ns_engine,&ns_build,&ns_intern,&ns_publish,&ns_walk,&fresh_hits,&busy_hits,&batch_count,&batch_valued})counter->store(0);'),
        ('        m.set("solverPassSeconds",pass_total);',
         '        m.set("batches",batch_count.load());m.set("batchLimit",batch_limit);\n'
         '        m.set("solverPassSeconds",pass_total);'),
            # What-if: weight of the true board among the search boards.
        ('    bool truth_known=false,truth_in_belief=false,truth_sampled=false,truth_added=false;',
         '    bool truth_known=false,truth_in_belief=false,truth_sampled=false,truth_added=false;\n'
         '    State truth_board;double truth_boost=1.,truth_prior=-1.,truth_reach_share=-1.;size_t truth_groups=0;'),
        ('                if(truth.turn==me){\n                    truth_known=true;',
         '                if(truth.turn==me){\n                    truth_known=true;truth_board=wanted;'),
        ('        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));\n        update_reaches();',
         '        truth_prior=truth_reach_share=-1.;truth_groups=groups.size();\n'
         '        if(truth_known){\n'
         '            for(size_t i=0;i<groups.size()&&truth_prior<0.;i++)for(auto& r:groups[i].roots){\n'
         '                const State& s=r.node->board;\n'
         '                if(r.node->histories[me]==history&&s.pieces==truth_board.pieces&&s.colors==truth_board.colors){\n'
         '                    truth_prior=groups[i].prior;truth_reach_share=y[i];\n'
         '                    if(truth_boost>1.){\n'
         '                        groups[i].prior*=truth_boost;double total=0.;\n'
         '                        for(auto& g:groups)total+=g.prior;\n'
         '                        for(auto& g:groups)g.prior/=total;\n'
         '                    }\n'
         '                    break;\n'
         '                }\n'
         '            }\n'
         '        }\n'
         '        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));\n        update_reaches();'),
        ('        if(truth_known){m.flag("truthInBelief",truth_in_belief);',
         '        if(truth_known){m.set("truthPrior",truth_prior);m.set("truthReachShare",truth_reach_share);m.set("truthGroups",truth_groups);}\n'
         '        if(truth_known){m.flag("truthInBelief",truth_in_belief);'),
            # Board weights from the plausibility of the opponent's moves.
        ('        std::function<void(const NodePtr&,double,double,double)> walk=\n        [&](const NodePtr& node,double reach_me,double reach_opp,double gift){\n            if((++visited&1023)==0)check_time(hard_deadline);\n            if(ply(node->board)==target_ply){\n                if(!node->terminal){\n                    Root r(node);r.counter_reach=reach_me;r.opponent_reach=reach_opp;\n                    r.gift=gift;r.alternate=value(node,hard_deadline)-gift;candidates.push_back(std::move(r));\n                }return;\n            }\n            if(node->children.empty()||ply(node->board)>target_ply)return;\n            auto& info=*node->info;double baseline=dot(info.rm.strategy,info.cf_values);\n            for(size_t i=0;i<node->children.size();i++){\n                double p=info.rm.strategy[i];\n                if(info.player==me)walk(node->children[i],reach_me*p,reach_opp,gift);\n                else walk(node->children[i],reach_me,reach_opp*p,gift+std::max(0.,baseline-info.cf_values[i]));\n            }\n        };\n        for(size_t gi=0;gi<groups.size();gi++){\n            auto& g=groups[gi];\n            for(size_t i=0;i<g.roots.size();i++)walk(g.roots[i].node,g.chance[i],g.reach,std::max(0.,margins[gi]-root_value));\n        }\n',
         "        // How plausible is each of the opponent's moves on this very board? A softmax of the engine's\n        // values for the positions they lead to, seen from the opponent's side, mixed with an even spread.\n        auto plausible=[&](const NodePtr& node){\n            size_t n=node->children.size();Vec result(n);double best=-infinity;\n            for(auto& child:node->children)best=std::max(best,-child->value);\n            double total=0.;\n            for(size_t i=0;i<n;i++){result[i]=std::exp((-node->children[i]->value-best)/like_temp);total+=result[i];}\n            for(auto& x:result)x=.9*x/total+.1/n;\n            return result;\n        };\n        std::function<void(const NodePtr&,double,double,double,double)> walk=\n        [&](const NodePtr& node,double reach_me,double reach_opp,double gift,double like){\n            if((++visited&1023)==0)check_time(hard_deadline);\n            if(ply(node->board)==target_ply){\n                if(!node->terminal){\n                    Root r(node);r.counter_reach=reach_me;r.opponent_reach=reach_opp;r.like=like;\n                    r.gift=gift;r.alternate=value(node,hard_deadline)-gift;candidates.push_back(std::move(r));\n                }return;\n            }\n            if(node->children.empty()||ply(node->board)>target_ply)return;\n            auto& info=*node->info;double baseline=dot(info.rm.strategy,info.cf_values);\n            Vec chosen;if(info.player!=me&&like_temp>0.)chosen=plausible(node);\n            for(size_t i=0;i<node->children.size();i++){\n                double p=info.rm.strategy[i];\n                if(info.player==me)walk(node->children[i],reach_me*p,reach_opp,gift,like);\n                else walk(node->children[i],reach_me,reach_opp*p,gift+std::max(0.,baseline-info.cf_values[i]),\n                          chosen.empty()?like:like*chosen[i]*double(chosen.size()));\n            }\n        };\n        for(size_t gi=0;gi<groups.size();gi++){\n            auto& g=groups[gi];\n            for(size_t i=0;i<g.roots.size();i++)\n                walk(g.roots[i].node,g.chance[i],g.reach,std::max(0.,margins[gi]-root_value),std::pow(std::max(1e-9,g.roots[i].like),like_memory));\n        }\n"),
        ('    double counter_reach=1.,opponent_reach=1.,gift=0.,sampling_mass=1.;',
         '    double counter_reach=1.,opponent_reach=1.,gift=0.,sampling_mass=1.;\n'
         '    double like=1.;   // plausibility of the opponent\'s moves leading to this board, 1 = average\n'
         '    bool scanned=false;   // brought in from the belief by the board model\'s scan\n'
         '    double scan_score=0.;bool scan_weighted=false;   // its log weight when it stands for a share of the boards not added'),
        ('        return kept;\n    }\n#include "live.inc"',
         '        {\n'
         '            // Scale so that the boards consistent with what we have seen average 1.\n'
         '            double sum=0.;size_t count=0;\n'
         '            for(auto& r:kept)if(r.node->histories[me]==actual_history){sum+=r.like;count++;}\n'
         '            if(count&&sum>0.)for(auto& r:kept)r.like=std::max(1e-6,std::min(1e6,r.like*count/sum));\n'
         '        }\n'
         '        return kept;\n    }\n#include "live.inc"'),
        ('    State truth_board;double truth_boost=1.,truth_prior=-1.,truth_reach_share=-1.;size_t truth_groups=0;',
         '    State truth_board;double truth_boost=1.,truth_prior=-1.,truth_reach_share=-1.;size_t truth_groups=0;\n'
         '    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.;'),
        ('        Vec y,coverage;\n        for(auto& g:groups){\n            double reach=0.,mass=0.;',
         '        Vec y,coverage,likes;\n        for(auto& g:groups){\n            double reach=0.,mass=0.;\n'
         '            {double plaus=0.;for(auto& r:g.roots)if(r.node->histories[me]==history)plaus=std::max(plaus,r.like);likes.push_back(plaus);}'),
        ('        for(size_t i=0;i<groups.size();i++)groups[i].prior=.5*(y[i]+((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size()));',
         '        if(!board_weights.empty()){\n'
         '            // Board model: the plausibility share of the prior follows the fitted score of each group\'s board.\n'
         '            double best=-infinity;Vec scores(groups.size(),-infinity);\n'
         '            for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots)if(r.node->histories[me]==history){\n'
         '                scores[i]=r.scan_weighted?r.scan_score:board_score(board_features(r,y[i]*double(groups.size()),1.),r.scanned);best=std::max(best,scores[i]);break;\n'
         '            }\n'
         '            for(size_t i=0;i<groups.size();i++)likes[i]=scores[i]==-infinity?0.:std::exp(std::max(-30.,scores[i]-best));\n'
         '        }\n'
         '        {double total=0.;for(double x:likes)total+=x;\n'
         '         for(auto& x:likes)x=total>0.?x/total:1./likes.size();}\n'
         '        for(size_t i=0;i<groups.size();i++)\n'
         '            groups[i].prior=prior_reach*y[i]+prior_like*likes[i]\n'
         '                +(1.-prior_reach-prior_like)*((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size());'),
        ('        truth_prior=truth_reach_share=-1.;truth_groups=groups.size();',
         '        truth_prior=truth_reach_share=truth_like_share=-1.;truth_groups=groups.size();'),
        ('                    truth_prior=groups[i].prior;truth_reach_share=y[i];',
         '                    truth_prior=groups[i].prior;truth_reach_share=y[i];truth_like_share=likes[i];'),
        ('m.set("truthReachShare",truth_reach_share);',
         'm.set("truthReachShare",truth_reach_share);m.set("truthLikeShare",truth_like_share);'),
            # Worst-case weighting and plausibility ranking for the carried-board limit.
        ('            auto& g=groups[i];g.reach=pmax*g.prior*g.enter.strategy[0]+(1-pmax)*selector->rm.strategy[i];',
         '            double keep=std::max(0.,pmax-selector_mix);\n'
         '            auto& g=groups[i];g.reach=keep*g.prior*g.enter.strategy[0]+(1-keep)*selector->rm.strategy[i];'),
        ('    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.;',
         '    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.;'),
        ('        if(roots_on_cap)dropped_on=keep_best(candidates,true,roots_on_cap);',
         '        if(roots_on_cap){\n'
         '            if(prior_like>0.){\n'
         '                // Keep the most plausible consistent boards.\n'
         '                std::vector<size_t> chosen;\n'
         '                for(size_t i=0;i<candidates.size();i++)if(candidates[i].node->histories[me]==actual_history)chosen.push_back(i);\n'
         '                if(chosen.size()>roots_on_cap){\n'
         '                    std::nth_element(chosen.begin(),chosen.begin()+roots_on_cap,chosen.end(),\n'
         '                                     [&](size_t a,size_t b){return candidates[a].like>candidates[b].like;});\n'
         '                    std::vector<bool> drop(candidates.size(),false);\n'
         '                    for(size_t k=roots_on_cap;k<chosen.size();k++)drop[chosen[k]]=true;\n'
         '                    std::vector<Root> rest;\n'
         '                    for(size_t i=0;i<candidates.size();i++)if(!drop[i])rest.push_back(std::move(candidates[i]));\n'
         '                    dropped_on=chosen.size()-roots_on_cap;candidates=std::move(rest);\n'
         '                }\n'
         '            }else dropped_on=keep_best(candidates,true,roots_on_cap);\n'
         '        }'),
            # Frontier completion.
        ('        WeightedRoots weighted;Vec weights;size_t actual_count=0;\n',
         "        // Frontier (see prepare.py): make every tracked board's replies to the chosen move available next turn.\n        size_t frontier_open=0;std::atomic<size_t> frontier_done{0};\n        if(frontier_seconds>0.&&!rounds){\n            std::vector<std::pair<double,NodePtr>> open;\n            for(auto& g:groups)for(auto& r:g.roots){\n                if(r.node->histories[me]!=history||r.node->children.size()<=choice)continue;\n                auto& reply=r.node->children[choice];\n                if(!reply->terminal&&reply->children.empty())open.emplace_back(g.prior,reply);\n            }\n            std::sort(open.begin(),open.end(),[](const std::pair<double,NodePtr>& a,const std::pair<double,NodePtr>& b){return a.first>b.first;});\n            frontier_open=open.size();\n            const double until=std::min(deadline-.05,now()+frontier_seconds);\n            std::atomic<size_t> next_open{0};std::vector<std::thread> crew;\n            for(auto& e:evaluators){\n                auto engine=e.get();\n                crew.emplace_back([&,engine](){\n                    try{\n                        for(size_t i;now()<until&&(i=next_open.fetch_add(1))<open.size();)\n                            if(expand(open[i].second,*engine))frontier_done.fetch_add(1);\n                    }catch(...){}       // out of time or memory: the frontier is optional\n                });\n            }\n            for(auto& member:crew)member.join();\n        }\n        WeightedRoots weighted;Vec weights;size_t actual_count=0;\n"),
        ('    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.;',
         '    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.,frontier_seconds=0.;'),
        ('        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);\n',
         '        m.set("droppedOnPath",dropped_on);m.set("droppedOffPath",dropped_off);\n'
         '        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());\n'),
            # King watch.
        ('    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.,frontier_seconds=0.;',
         '    double truth_like_share=-1.,like_temp=.1,like_memory=.5,prior_reach=.5,prior_like=0.,selector_mix=0.,frontier_seconds=0.;\n'
         '    double king_watch=1.,silent_prior=0.,silent_share=0.,silent_target=0.;size_t king_extra=0,silent_roots=0,silent_added=0;\n'
         '    // Is our king attacked on this board by enemy men none of which we can see?\n'
         '    bool silent_attack(const State& s) const {\n'
         '        U king=s.pieces[5]&s.colors[me];if(!king)return false;\n'
         '        int k=__builtin_ctzll(king);U theirs=s.colors[!me],occupied=s.occupied();\n'
         '        U attackers=((pawns[me][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|\n'
         '                     (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|\n'
         '                     (slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;\n'
         '        return attackers&&!(attackers&::visible(s,me));\n'
         '    }'),
        ('            for(auto& x:result)x=.9*x/total+.1/n;\n            return result;',
         '            for(auto& x:result)x=.9*x/total+.1/n;\n'
         '            return result;'),
        ('            Vec chosen;if(info.player!=me&&like_temp>0.)chosen=plausible(node);',
         '            Vec chosen;if(info.player!=me&&like_temp>0.&&reach_me>0.)chosen=plausible(node);'),
        ('            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;next.push_back(std::move(root));\n        }\n',
         '            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;\n'
         '            next.push_back(std::move(root));\n        }\n'
         '        silent_added=0;silent_share=0.;silent_target=0.;\n'
         '        if(king_watch>1.){\n'
         '            // Share of compatible boards on which our king is under an unseen attack, from a sample of\n'
         '            // the belief; up to king_extra of them join the search boards so the search can see them.\n'
         '            std::unordered_set<State,Hash> have;\n'
         '            for(auto& r:next)if(r.node->histories[me]==history)have.insert(r.node->board);\n'
         '            size_t scanned=0,found=0;\n'
         '            for(auto index:sample_indices(belief.states.size(),std::min(belief.states.size(),size_t(4096)),rng)){\n'
         '                const State& board=belief.states[index];scanned++;\n'
         '                if(!silent_attack(board))continue;\n'
         '                found++;\n'
         '                if(silent_added>=king_extra||have.count(board))continue;\n'
         '                std::array<Hist,2> h{};\n'
         '                h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));\n'
         '                Root root(leaf(board,h));root.fresh=true;root.sampling_mass=1.;next.push_back(std::move(root));\n'
         '                have.insert(board);silent_added++;fresh_roots++;\n'
         '            }\n'
         '            silent_share=scanned?double(found)/scanned:0.;\n'
         '            silent_target=king_watch*silent_share/(king_watch*silent_share+1.-silent_share);\n'
         '            // Give the attack boards among the search boards that total weight, however many there are.\n'
         '            double attack_sum=0.,other_sum=0.;\n'
         '            for(auto& r:next)if(r.node->histories[me]==history)(silent_attack(r.node->board)?attack_sum:other_sum)+=r.like;\n'
         '            if(attack_sum>0.&&other_sum>0.&&silent_target>0.&&silent_target<1.){\n'
         '                double factor=silent_target*other_sum/((1.-silent_target)*attack_sum);\n'
         '                for(auto& r:next)if(r.node->histories[me]==history&&silent_attack(r.node->board))r.like*=factor;\n'
         '            }\n'
         '        }\n'),
        ('        truth_prior=truth_reach_share=truth_like_share=-1.;truth_groups=groups.size();',
         '        silent_roots=0;silent_prior=0.;\n'
         '        for(auto& g:groups)for(auto& r:g.roots)if(r.node->histories[me]==history&&silent_attack(r.node->board)){silent_roots++;silent_prior+=g.prior;break;}\n'
         '        truth_prior=truth_reach_share=truth_like_share=-1.;truth_groups=groups.size();'),
        ('        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());\n',
         '        m.set("frontierOpen",frontier_open);m.set("frontierExpanded",frontier_done.load());\n'
         '        m.set("silentRoots",silent_roots);m.set("silentPrior",silent_prior);m.set("silentAdded",silent_added);\n'
         '        m.set("silentShare",silent_share);m.set("silentTarget",silent_target);\n'),
            # Unseen attack credit.
        ('    bool silent_attack(const State& s) const {\n'
         '        U king=s.pieces[5]&s.colors[me];if(!king)return false;\n'
         '        int k=__builtin_ctzll(king);U theirs=s.colors[!me],occupied=s.occupied();\n'
         '        U attackers=((pawns[me][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|\n'
         '                     (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|\n'
         '                     (slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;\n'
         '        return attackers&&!(attackers&::visible(s,me));\n'
         '    }',
         '    bool silent_attack(const State& s) const {return silent_attack_on(s,me);}\n'
         '    // Is this side\'s king attacked by enemy men none of which it can see?\n'
         '    bool silent_attack_on(const State& s,bool victim) const {\n'
         '        U king=s.pieces[5]&s.colors[victim];if(!king)return false;\n'
         '        int k=__builtin_ctzll(king);U theirs=s.colors[!victim],occupied=s.occupied();\n'
         '        U attackers=((pawns[victim][k]&s.pieces[0])|(knights[k]&s.pieces[1])|(kings[k]&s.pieces[5])|\n'
         '                     (slides(k,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|\n'
         '                     (slides(k,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&theirs;\n'
         '        return attackers&&!(attackers&::visible(s,victim));\n'
         '    }\n'
         '    double leaf_silent=0.;'),
        ('                children[i]->value=leaf;\n',
         '                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(boards[i],!me))leaf=std::min(.999,leaf+leaf_silent*(1.-leaf));\n'
         '                children[i]->value=leaf;\n'),
        ('                children[i]->value=worth;\n',
         '                if(leaf_silent>0.&&node->board.turn==me&&silent_attack_on(item.boards[i],!me))worth=std::min(.999,worth+leaf_silent*(1.-worth));\n'
         '                children[i]->value=worth;\n'),
            # Final move from the averaged strategy.
        ('        Vec held;double held_from=constructed,held_mark=constructed;\n',
         '        Vec held;double held_from=constructed,held_mark=constructed;\n'
         '        Vec mean;      // root strategy integrated over the second half of the search\n'),
        ('                            if(elapsed>=.5*(loop_end-constructed)){held[top]+=t-std::max(held_from,held_mark);}\n',
         '                            if(mean.size()!=policy.size())mean.assign(policy.size(),0.);\n'
         '                            if(elapsed>=.5*(loop_end-constructed)){\n'
         '                                double span=t-std::max(held_from,held_mark);held[top]+=span;\n'
         '                                for(size_t a=0;a<policy.size();a++)mean[a]+=span*policy[a];\n'
         '                            }\n'),
        ('            if(hold_choice)choice=longest;\n        }\n',
         '            if(hold_choice)choice=longest;\n        }\n'
         '        const size_t last_choice=choice;size_t mean_choice=choice;double mean_share=0.;\n'
         '        if(pmax!=0.&&mean.size()==played.size()){\n'
         '            double total=0.;for(double x:mean)total+=x;\n'
         '            if(total>0.){\n'
         '                mean_choice=size_t(std::max_element(mean.begin(),mean.end())-mean.begin());mean_share=mean[mean_choice]/total;\n'
         '                if(final_rule==1)choice=mean_choice;\n'
         '                else if(final_rule==2){\n'
         '                    Vec kept(mean.size());double kept_total=0.;\n'
         '                    for(size_t a=0;a<mean.size();a++)if(mean[a]/total>=final_floor){kept[a]=mean[a];kept_total+=mean[a];}\n'
         '                    if(kept_total>0.){for(auto& x:kept)x/=kept_total;choice=draw(kept,rng);}else choice=mean_choice;\n'
         '                }\n'
         '            }\n'
         '        }\n'),
        ('        m.flag("heldDiffers",held_differs);',
         '        m.flag("heldDiffers",held_differs);\n'
         '        m.text("lastMove",uci(actual->actions.at(last_choice)));m.text("meanMove",uci(actual->actions.at(mean_choice)));\n'
         '        m.text("heldMove",uci(actual->actions.at(longest)));m.set("meanShare",mean_share);m.set("lastShare",actual->rm.strategy.at(last_choice));'),
        ('    bool stopped_early=false,budget_from_start=false,hold_choice=false;',
         '    bool stopped_early=false,budget_from_start=false,hold_choice=false;\n'
         '    int final_rule=0;double final_floor=.2;'),
            # Independent searches: settings copy and the averaged root strategy.
        ('    int final_rule=0;double final_floor=.2;',
         '    int final_rule=0;double final_floor=.2;\n'
         '    Vec root_mean;      // averaged root strategy of the last search, one entry per root move\n'
         '    void copy_settings(const Search& o){\n'
         '        sampler_client=o.sampler_client;tactical_enabled=o.tactical_enabled;min_worlds=o.min_worlds;\n'
         '        expand_pause=o.expand_pause;max_nodes=o.max_nodes;max_rss_mib=o.max_rss_mib;leaf_see=o.leaf_see;leaf_hide=o.leaf_hide;\n'
         '        expand_pause_cap=o.expand_pause_cap;solve_tail=o.solve_tail;adaptive_base=o.adaptive_base;adaptive_hold=o.adaptive_hold;\n'
         '        budget_from_start=o.budget_from_start;hold_choice=o.hold_choice;roots_on_cap=o.roots_on_cap;roots_off_cap=o.roots_off_cap;\n'
         '        roots_off_ratio=o.roots_off_ratio;batch_limit=o.batch_limit;batch_factor=o.batch_factor;like_temp=o.like_temp;\n'
         '        like_memory=o.like_memory;prior_reach=o.prior_reach;prior_like=o.prior_like;selector_mix=o.selector_mix;\n'
         '        frontier_seconds=o.frontier_seconds;king_watch=o.king_watch;king_extra=o.king_extra;leaf_silent=o.leaf_silent;\n'
         '        final_rule=o.final_rule;final_floor=o.final_floor;board_weights=o.board_weights;\n'
         '    }'),
        ('root_actions=actual->actions;root_values=actual->utilities;root_choice=choice;',
         'root_actions=actual->actions;root_values=actual->utilities;root_choice=choice;\n'
         '        root_mean.assign(actual->actions.size(),0.);\n'
         '        {double total=0.;for(double x:mean)total+=x;\n'
         '         if(pmax!=0.&&mean.size()==root_mean.size()&&total>0.)for(size_t a=0;a<mean.size();a++)root_mean[a]=mean[a]/total;\n'
         '         else root_mean.at(choice)=1.;}'),
            # Board log for training.
        ('        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));\n        update_reaches();',
         '        if(!root_log.empty()&&truth_known){\n            // Training data: features of the boards consistent with what we have seen, and which one is real.\n'
         '            struct Row {std::array<double,14> x;bool truth;};\n'
         '            std::vector<Row> rows;\n'
         '            for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots){\n'
         '                if(r.node->histories[me]!=history)continue;\n'
         '                const State& s=r.node->board;Row row{};\n'
         '                row.x=board_features(r,y[i]*double(groups.size()),groups[i].prior*double(groups.size()));\n'
         '                row.truth=s.pieces==truth_board.pieces&&s.colors==truth_board.colors;\n'
         '                rows.push_back(row);\n'
         '            }\n'
         '            long truth_at=-1;\n            if(rows.size()>96){\n                std::mt19937_64 pick(generation*0x9e3779b97f4a7c15ULL+rows.size());\n                std::vector<Row> kept;\n                for(auto& row:rows)if(row.truth)kept.push_back(row);\n                std::shuffle(rows.begin(),rows.end(),pick);\n                for(auto& row:rows)if(!row.truth&&kept.size()<96)kept.push_back(row);\n                rows.swap(kept);\n            }\n            for(size_t k=0;k<rows.size();k++)if(rows[k].truth){truth_at=long(k);break;}\n            std::ofstream out(root_log,std::ios::app);\n            out<<"{\\"generation\\":"<<generation<<",\\"belief\\":"<<belief.states.size()<<",\\"groups\\":"<<groups.size()\n               <<",\\"inBelief\\":"<<(truth_in_belief?"true":"false")<<",\\"truth\\":"<<truth_at<<",\\"x\\":[";\n            for(size_t k=0;k<rows.size();k++){\n                out<<(k?",[":"[");\n                for(size_t j=0;j<rows[k].x.size();j++)out<<(j?",":"")<<rows[k].x[j];\n                out<<"]";\n            }\n            out<<"]}\\n";\n        }\n        selector=std::make_shared<Info>(Identity{!me,generation},std::vector<Move>(groups.size()));\n        update_reaches();'),
        ('    Vec root_mean;      // averaged root strategy of the last search, one entry per root move\n',
         '    Vec root_mean;      // averaged root strategy of the last search, one entry per root move\n'
         '    std::string root_log;\n'
         '    // Board model (see prepare.py): features of one search board, as logged for training and as scored in play.\n'
         '    Vec board_weights;\n'
         '    std::array<double,14> board_features(const Root& r,double reach_lift,double prior_lift) const {\n'
         '        static const double worth[6]={1.,3.,3.,5.,9.,0.};\n'
         '        auto attackers_of=[](const State& s,int q,bool by){\n'
         '            U own=s.colors[by],occupied=s.occupied();\n'
         '            return ((pawns[!by][q]&s.pieces[0])|(knights[q]&s.pieces[1])|(kings[q]&s.pieces[5])|\n'
         '                    (slides(q,occupied,true,false)&(s.pieces[2]|s.pieces[4]))|\n'
         '                    (slides(q,occupied,false,true)&(s.pieces[3]|s.pieces[4])))&own;\n'
         '        };\n'
         '        const State& s=r.node->board;\n'
         '        U seen=::visible(s,me),ours=s.colors[me],theirs=s.colors[!me];\n'
         '        double hit=0.,loose=0.,loose_worth=0.;\n'
         '        for(U rest=ours&~s.pieces[5];rest;){\n'
         '            int q=pop(rest);U attackers=attackers_of(s,q,!me);\n'
         '            if(!attackers||(attackers&seen))continue;\n'
         '            hit++;\n'
         '            if(!attackers_of(s,q,me)){loose++;loose_worth=std::max(loose_worth,worth[s.kind(q)]);}\n'
         '        }\n'
         '        int home=me?56:0;       // the enemy back rank\n'
         '        double undeveloped=__builtin_popcountll(theirs&(s.pieces[1]|s.pieces[2]|s.pieces[3]|s.pieces[4])&(U(0xef)<<home));\n'
         '        double king_home=(s.pieces[5]&theirs&bit(home+4))?1.:0.;\n'
         '        double pressure=0.;\n'
         '        if(U king=s.pieces[5]&ours){\n'
         '            for(U ring=kings[__builtin_ctzll(king)];ring;)pressure+=attacked(s,pop(ring),!me);\n'
         '        }\n'
         '        return {r.like,r.sampling_mass,r.fresh?1.:0.,reach_lift,r.node->value,silent_attack(s)?1.:0.,hit,loose,loose_worth,\n'
         '                undeveloped,king_home,pressure,prior_lift,double(__builtin_popcountll(theirs&~seen))};\n'
         '    }\n'
         "    // The fitted model's score for those features (the transforms match analysis/board_model_fit.py).\n"
         '    double board_score(const std::array<double,14>& x,bool scanned=false) const {\n'
         '        if(board_weights.size()==11){\n'
         '            // The model over the whole belief: a scanned-in board is scored as a board outside the search.\n'
         '            const double r=scanned?0.:1.;\n'
         '            const double g[11]={r,r*std::log(std::max(1e-4,std::min(1e4,x[0]))),x[4],x[5],x[6],x[7],x[8]/9.,x[9]/7.,x[10],x[11]/8.,r*(1.-x[2])};\n'
         '            double total=0.;for(size_t j=0;j<11;j++)total+=board_weights[j]*g[j];\n'
         '            return total;\n'
         '        }\n'
         '        const double f[12]={std::log(std::max(1e-4,std::min(1e4,x[0]))),std::log(std::max(1e-3,std::min(1e3,x[1]))),x[2],\n'
         '                            std::log(std::max(1e-3,std::min(1e3,x[3]))),x[4],x[5],x[6],x[7],x[8]/9.,x[9]/7.,x[10],x[11]/8.};\n'
         '        double score=0.;\n'
         '        for(size_t j=0;j<12&&j<board_weights.size();j++)score+=board_weights[j]*f[j];\n'
         '        return score;\n'
         '    }\n'),
            # Scan sample in the board log.
        ('            out<<"]}\\n";\n',
         '            out<<"]";\n            // A sample of compatible boards that are not search boards, with the true board if it is one of them,\n            // each valued like a search board: training data for choosing boards from the belief.\n            if(truth_in_belief){\n                std::ostringstream scan;\n                std::unordered_set<State,Hash> have;\n                for(auto& r:roots)if(r.node->histories[me]==history)have.insert(r.node->board);\n                std::vector<const State*> picks;const State* real=nullptr;\n                std::mt19937_64 dice(generation*0x2545f4914f6cdd1dULL+belief.states.size());\n                size_t stride=std::max(size_t(1),belief.states.size()/200000),others=0;\n                for(size_t i=0;i<belief.states.size();i++){\n                    const State& s=belief.states[i];\n                    bool is_real=s.pieces==truth_board.pieces&&s.colors==truth_board.colors;\n                    if(!is_real&&i%stride)continue;\n                    if(have.count(s))continue;\n                    if(is_real){real=&s;continue;}\n                    others++;\n                    if(picks.size()<48)picks.push_back(&s);\n                    else{size_t j=dice()%others;if(j<48)picks[j]=&s;}\n                }\n                if(real)picks.push_back(real);\n                building=true;\n                try{\n                    for(size_t k=0;k<picks.size();k++){\n                        std::array<Hist,2> h{};\n                        h[me]=history;h[!me]=recall.append(0,"scan:"+std::to_string(generation)+":"+to_fen(*picks[k]));\n                        Root probe(leaf(*picks[k],h));probe.fresh=true;\n                        expand(probe.node,*evaluators[0]);\n                        auto x=board_features(probe,0.,0.);\n                        scan<<(k?",[":"[");\n                        for(size_t j=0;j<x.size();j++)scan<<(j?",":"")<<x[j];\n                        scan<<"]";\n                    }\n                }catch(...){building=false;out<<"}\\n";throw;}\n                building=false;\n                out<<",\\"rest\\":"<<others*stride<<",\\"scanTruth\\":"<<(real?long(picks.size())-1:-1)<<",\\"scan\\":["<<scan.str()<<"]";\n            }\n            out<<"}\\n";\n'),
            # Board-model scan.
        ('        if(next.empty())throw std::runtime_error("Empty search root");\n',
         '        scan_done=scan_added=0;\n        if(scan_seconds>0.&&board_weights.size()==11&&belief.states.size()>1){\n            // Scan (see prepare.py): value compatible boards that are not search boards and bring in the best-scored.\n            std::unordered_set<State,Hash> have;\n            for(auto& r:next)if(r.node->histories[me]==history)have.insert(r.node->board);\n            std::vector<size_t> order;\n            if(belief.states.size()<=scan_limit){\n                order.resize(belief.states.size());std::iota(order.begin(),order.end(),size_t(0));std::shuffle(order.begin(),order.end(),rng);\n            }else order=sample_indices(belief.states.size(),scan_limit,rng);\n            struct Probe {Root root;double score;};\n            std::vector<Probe> probes;std::mutex probe_mutex;std::atomic<size_t> cursor{0};\n            const double until=std::min(hard_deadline-.05,now()+scan_seconds);\n            building=true;\n            std::vector<std::thread> crew;\n            for(auto& e:evaluators){\n                auto engine=e.get();\n                crew.emplace_back([&,engine](){\n                    try{\n                        for(size_t k;now()<until&&(k=cursor.fetch_add(1))<order.size();){\n                            const State& board=belief.states[order[k]];\n                            if(have.count(board))continue;\n                            NodePtr node;\n                            {\n                                Turn guard(*this);\n                                std::array<Hist,2> h{};\n                                h[me]=history;h[!me]=recall.append(0,"fresh:"+std::to_string(generation)+":"+to_fen(board));\n                                node=leaf(board,h);\n                            }\n                            Root probe(node);probe.fresh=true;probe.scanned=true;\n                            expand(probe.node,*engine);\n                            double score=board_score(board_features(probe,0.,0.),true);\n                            std::lock_guard<std::mutex> hold(probe_mutex);\n                            probes.push_back({std::move(probe),score});\n                        }\n                    }catch(...){}       // out of time: keep what was valued\n                });\n            }\n            for(auto& member:crew)member.join();\n            building=false;\n            scan_done=probes.size();\n            std::sort(probes.begin(),probes.end(),[](const Probe& a,const Probe& b){return a.score>b.score;});\n            size_t top=std::min(std::min(scan_top,scan_keep),probes.size());\n            for(size_t k=0;k<top;k++){next.push_back(std::move(probes[k].root));scan_added++;fresh_roots++;}\n            if(probes.size()>top&&scan_keep>top){\n                // The rest: a sample in proportion to weight, each standing for an equal share of what was not added.\n                size_t outside=belief.states.size()>have.size()?belief.states.size()-have.size():probes.size();\n                double best=probes[top].score,mass=0.;\n                for(size_t k=top;k<probes.size();k++)mass+=std::exp(probes[k].score-best);\n                double scale=double(std::max(outside,probes.size())-top)/double(probes.size()-top);\n                size_t draw_count=std::min(scan_keep-top,probes.size()-top);\n                std::vector<std::pair<double,size_t>> keys;\n                for(size_t k=top;k<probes.size();k++){\n                    double u=std::max(std::numeric_limits<double>::min(),std::generate_canonical<double,53>(rng));\n                    keys.emplace_back(probes[k].score-std::log(-std::log(u)),k);\n                }\n                std::partial_sort(keys.begin(),keys.begin()+draw_count,keys.end(),std::greater<>());\n                double each=best+std::log(mass*scale/double(draw_count));\n                for(size_t j=0;j<draw_count;j++){\n                    Root& chosen=probes[keys[j].second].root;chosen.scan_score=each;chosen.scan_weighted=true;\n                    next.push_back(std::move(chosen));scan_added++;fresh_roots++;\n                }\n            }\n        }\n        if(next.empty())throw std::runtime_error("Empty search root");\n'),
        ('    Vec board_weights;\n',
         '    Vec board_weights;\n'
         '    double scan_seconds=0.;size_t scan_limit=4000,scan_keep=64,scan_top=32,scan_done=0,scan_added=0;\n'),
        ('        m.set("silentRoots",silent_roots);',
         '        m.set("scanned",scan_done);m.set("scanAdded",scan_added);\n'
         '        m.set("silentRoots",silent_roots);'),
        ('        final_rule=o.final_rule;final_floor=o.final_floor;board_weights=o.board_weights;\n',
         '        final_rule=o.final_rule;final_floor=o.final_floor;board_weights=o.board_weights;\n'
         '        scan_seconds=o.scan_seconds;scan_limit=o.scan_limit;scan_keep=o.scan_keep;scan_top=o.scan_top;\n'),
            # End-of-search board log.
        ('        Metrics m;m.text("implementation","cpp");\n',
         '        if(!root_log.empty()&&truth_known){\n            // Training data, end of search: the same boards with the value the search itself reached for each.\n            std::ofstream out(root_log,std::ios::app);std::ostringstream body;long truth_at=-1;size_t count=0;\n            try{\n                for(auto& g:groups)for(auto& r:g.roots){\n                    if(count>=400||r.node->histories[me]!=history)continue;\n                    auto x=board_features(r,0.,0.);\n                    double searched=value(r.node,hard_deadline);\n                    const State& s=r.node->board;\n                    if(s.pieces==truth_board.pieces&&s.colors==truth_board.colors)truth_at=long(count);\n                    body<<(count?",[":"[");\n                    for(size_t j=0;j<x.size();j++)body<<(j?",":"")<<x[j];\n                    body<<","<<searched<<","<<(r.scanned?1:0)<<","<<g.reach*double(groups.size())<<"]";count++;\n                }\n                out<<"{\\"final\\":true,\\"generation\\":"<<generation<<",\\"belief\\":"<<belief.states.size()<<",\\"truth\\":"<<truth_at<<",\\"x\\":["<<body.str()<<"]}\\n";\n            }catch(const Deadline&){}\n        }\n        Metrics m;m.text("implementation","cpp");\n'),
        # Move model: the belief's own weights choose and weigh the search boards.
        ('    const StateWeights* opponent_weights=nullptr;\n',
         '    const StateWeights* opponent_weights=nullptr;\n'
         '    // Move model (see prepare.py): the belief\'s own weights choose and weigh the search boards.\n'
         '    const Pool* weight_pool=nullptr;size_t weight_roots=256,weight_top=0,weight_dropped=0;bool weighted_now=false,weight_hybrid=false;double prior_weight=0.;\n'
         '    std::unordered_map<State,std::pair<double,size_t>,Hash> weight_selected;   // board -> (weight it stands for, index in the belief)\n'
         '    double truth_weight=-1.,belief_effective=0.;long truth_rank=-1;\n'),
        ('std::pow(std::max(1e-9,g.roots[i].like),like_memory));',
         '(weighted_now&&!weight_hybrid)?1.:std::pow(std::max(1e-9,g.roots[i].like),like_memory));'),
        ('Vec chosen;if(info.player!=me&&like_temp>0.&&reach_me>0.)chosen=plausible(node);',
         'Vec chosen;if(info.player!=me&&like_temp>0.&&reach_me>0.&&(!weighted_now||weight_hybrid))chosen=plausible(node);'),
        ('        dropped_on=dropped_off=0;\n', r'''        weight_dropped=0;
        if(weighted_now&&weight_pool){
            // Move model: the search boards are a draw from the whole belief by weight. A carried board
            // stays only if it was drawn; its plausibility is the weight it stands for (1 = an even share),
            // shared when the same board was reached along several of the opponent's histories.
            weight_select(*weight_pool,weight_roots,weight_top);
            std::unordered_map<State,size_t,Hash> copies;
            for(auto& r:candidates)if(r.node->histories[me]==actual_history&&weight_selected.count(r.node->board))copies[r.node->board]++;
            std::vector<Root> drawn;drawn.reserve(candidates.size());
            for(auto& r:candidates){
                if(r.node->histories[me]!=actual_history){drawn.push_back(std::move(r));continue;}
                auto it=weight_selected.find(r.node->board);
                if(it==weight_selected.end()){
                    // Hybrid: a carried board that was not drawn stays, on v9's terms (its engine plausibility).
                    if(weight_hybrid){r.mass=0.;drawn.push_back(std::move(r));}else weight_dropped++;
                    continue;
                }
                const double stands=it->second.first/double(copies[r.node->board]);
                if(weight_hybrid)r.mass=stands;else r.like=stands;
                drawn.push_back(std::move(r));
            }
            candidates=std::move(drawn);
        }
        dropped_on=dropped_off=0;
'''),
        ('if(count&&sum>0.)for(auto& r:kept)r.like=', 'if(count&&sum>0.&&(!weighted_now||weight_hybrid))for(auto& r:kept)r.like='),
        ('        generation++;\n        phase="harvest";\n',
         '        generation++;\n'
         '        weight_pool=&belief;weighted_now=belief.weights.size()==belief.states.size()&&belief.states.size()>1;\n'
         '        phase="harvest";\n'),
        ('        if(sampler_client && wanted)picked=learned_draw(belief,wanted,accept);\n',
         '        if(weighted_now){for(auto& entry:weight_selected)if(!represented.count(entry.first))picked.push_back({entry.second.second,entry.second.first});}\n'
         '        else if(sampler_client && wanted)picked=learned_draw(belief,wanted,accept);\n'),
        ('            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=selected.mass;\n',
         '            Root root(leaf(board,h));root.fresh=true;root.sampling_mass=weighted_now?1.:selected.mass;\n'
         '            if(weighted_now){if(weight_hybrid){root.mass=selected.mass;root.by_weight=true;}else root.like=selected.mass;}\n'),
        ('    void construct(const Pool& belief,Hist history) {\n', r'''    // The search boards, drawn from the whole belief by weight. The `top` heaviest boards are taken for
    // certain and stand for their own weight. The remaining places are filled by priority sampling on the
    // rest: board i gets priority w_i/u_i, the highest are taken, and each stands for max(w_i, the first
    // priority left out), so that together they stand for all the weight not taken for certain.
    // Masses are relative to an even share of the belief.
    void weight_select(const Pool& belief,size_t count,size_t top){
        weight_selected.clear();
        const size_t n=belief.states.size();
        if(!n||!count)return;
        const double scale=double(n);
        const size_t k=std::min(count,n),certain=std::min(top,k);
        std::vector<std::pair<double,size_t>> keys;keys.reserve(n);
        for(size_t i=0;i<n;i++)keys.emplace_back(double(belief.weights[i]),i);
        weight_selected.reserve(2*k);
        if(certain&&certain<n)std::nth_element(keys.begin(),keys.begin()+certain,keys.end(),std::greater<>());
        for(size_t j=0;j<certain;j++)
            weight_selected.emplace(belief.states[keys[j].second],std::make_pair(std::max(1e-12,keys[j].first*scale),keys[j].second));
        if(k==certain)return;
        for(size_t j=certain;j<n;j++){
            if((j&4095)==0)check_time(hard_deadline);
            keys[j].first/=std::max(1e-12,std::generate_canonical<double,53>(rng));
        }
        const size_t drawn=k-certain;double tau=0.;
        if(n-certain>drawn){
            std::nth_element(keys.begin()+certain,keys.begin()+certain+drawn,keys.end(),std::greater<>());
            tau=keys[certain+drawn].first;
        }
        for(size_t j=certain;j<certain+drawn;j++){
            size_t i=keys[j].second;
            weight_selected.emplace(belief.states[i],std::make_pair(std::max(1e-12,std::max(double(belief.weights[i]),tau)*scale),i));
        }
    }
    void construct(const Pool& belief,Hist history) {
'''),
        ('        scan_done=scan_added=0;\n', r'''        truth_weight=-1.;truth_rank=-1;belief_effective=0.;
        if(weighted_now){
            // Diagnostics: how concentrated the weights are, and where the true board stands when it is known.
            double squares=0.,mine=-1.;
            for(size_t i=0;i<belief.states.size();i++){
                double w=belief.weights[i];squares+=w*w;
                if(truth_known&&mine<0.){
                    const State& s=belief.states[i];
                    if(s.pieces==truth_board.pieces&&s.colors==truth_board.colors&&s.turn==truth_board.turn)mine=w;
                }
            }
            belief_effective=squares>0.?1./squares:0.;
            if(mine>=0.){
                truth_weight=mine*double(belief.states.size());truth_rank=0;
                for(float w:belief.weights)truth_rank+=w>mine;
            }
        }
        scan_done=scan_added=0;
'''),
        ('        m.set("scanned",scan_done);m.set("scanAdded",scan_added);\n',
         '        m.set("scanned",scan_done);m.set("scanAdded",scan_added);\n'
         '        m.flag("weightedBelief",weighted_now);m.set("truthBeliefLift",truth_weight);m.set("truthBeliefRank",double(truth_rank));\n'
         '        m.set("beliefEffective",belief_effective);m.set("weightDropped",weight_dropped);\n'),
        # King check: each move's chance of leaving our king capturable, on the search's boards and on the whole weighted belief.
        ('    std::vector<Move> root_actions;Vec root_values;size_t root_choice=0;\n', r'''    std::vector<Move> root_actions;Vec root_values;size_t root_choice=0;
    Vec root_king_sample;   // per root move: share of the search's own board weight on which it leaves our king capturable
    // The same share over every compatible board, by belief weight. Stops at the deadline with what it has.
    Vec king_loss_shares(const Pool& belief,double deadline,size_t& scanned) const {
        Vec loss(root_actions.size());double total=0.;scanned=0;
        const bool weighted=belief.weights.size()==belief.states.size();
        for(size_t i=0;i<belief.states.size();i++){
            if((i&1023)==0&&now()>=deadline)break;
            const double w=weighted?belief.weights[i]:1.;
            if(w<=0.)continue;
            const State& s=belief.states[i];
            policy::KingWatch watch(s,me);total+=w;scanned++;
            for(size_t a=0;a<root_actions.size();a++)if(policy::king_falls(s,watch,root_actions[a],me))loss[a]+=w;
        }
        if(total>0.)for(auto& x:loss)x/=total;
        return loss;
    }
'''),
        ('        Metrics m;m.text("implementation","cpp");\n', r'''        root_king_sample.assign(actual->actions.size(),0.);
        for(size_t i=0;i<weighted.size();i++){
            const State& s=weighted[i].first->board;policy::KingWatch watch(s,me);
            for(size_t a=0;a<actual->actions.size();a++)if(policy::king_falls(s,watch,actual->actions[a],me))root_king_sample[a]+=weights[i];
        }
        Metrics m;m.text("implementation","cpp");
'''),
        # The true board's whole prior: the same board can stand under several of the opponent's histories.
        ('        if(!root_log.empty()&&truth_known){\n            // Training data: features of the boards consistent with what we have seen, and which one is real.\n', r'''        truth_prior_all=-1.;truth_copies=0;
        if(truth_known)for(auto& g:groups)for(auto& r:g.roots){
            const State& s=r.node->board;
            if(r.node->histories[me]==history&&s.pieces==truth_board.pieces&&s.colors==truth_board.colors){
                truth_prior_all=std::max(0.,truth_prior_all)+g.prior;truth_copies++;break;
            }
        }
        if(!root_log.empty()&&truth_known){
            // Training data: features of the boards consistent with what we have seen, and which one is real.
'''),
        ('    double truth_weight=-1.,belief_effective=0.;long truth_rank=-1;\n',
         '    double truth_weight=-1.,belief_effective=0.,truth_prior_all=-1.;long truth_rank=-1;size_t truth_copies=0;\n'),
        ('m.set("beliefEffective",belief_effective);m.set("weightDropped",weight_dropped);\n',
         'm.set("beliefEffective",belief_effective);m.set("weightDropped",weight_dropped);\n'
         '        m.set("truthPriorAll",truth_prior_all);m.set("truthCopies",truth_copies);\n'),
        # Hybrid board set: v9's carried boards with their engine plausibility, plus boards drawn from the belief by weight.
        ('    double like=1.;   // plausibility of the opponent\'s moves leading to this board, 1 = average\n',
         '    double like=1.;   // plausibility of the opponent\'s moves leading to this board, 1 = average\n'
         '    double mass=0.;   // hybrid: the belief weight this board stands for when it was drawn by weight (1 = an even share)\n'
         '    bool by_weight=false;   // hybrid: new this search, drawn by weight; it takes no part of the plausibility or reach shares\n'),
        ('        y=normalized(std::move(y));\n',
         '        Vec masses(groups.size(),0.);\n'
         '        if(weighted_now&&weight_hybrid)for(size_t i=0;i<groups.size();i++)for(auto& r:groups[i].roots)if(r.node->histories[me]==history){\n'
         '            masses[i]=r.mass;if(r.by_weight){likes[i]=0.;y[i]=0.;}break;\n'
         '        }\n'
         '        {double total=0.;for(double x:masses)total+=x;if(total>0.)for(auto& x:masses)x/=total;}\n'
         '        y=normalized(std::move(y));\n'),
        ('            groups[i].prior=prior_reach*y[i]+prior_like*likes[i]\n'
         '                +(1.-prior_reach-prior_like)*((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size());\n',
         '        {\n'
         '            // Hybrid: a further share of the prior goes to the boards drawn by weight, in proportion to what each stands for.\n'
         '            const double by_mass=(weighted_now&&weight_hybrid)?prior_weight:0.;\n'
         '            groups[i].prior=prior_reach*y[i]+prior_like*likes[i]+by_mass*masses[i]\n'
         '                +(1.-prior_reach-prior_like-by_mass)*((king_sampling||opponent_weights||sampler_client)?coverage[i]:1./groups.size());\n'
         '        }\n'),
    ],
    'native/belief.cpp': [
        ('#include <exception>\n', '#include <atomic>\n#include <condition_variable>\n#include <deque>\n#include <exception>\n#include <mutex>\n#include <thread>\n'),
        ('    size_t overflow_sample=0,spare_limit=0;\n',
         '    size_t overflow_sample=0,spare_limit=0;\n'
         '    // Faster update (see prepare.py): 0 = as submitted; verify compares with the submitted update.\n'
         '    size_t threads=0;bool verify=false;uint64_t verified=0;double fast_seconds=0.,plain_seconds=0.;\n'),
        ('        for(const auto& s:pool.states) {\n            if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});\n            else add(s,pool.pending,pool.side);\n        }\n',
         '        if(enemy&&pool.threads>0){\n            auto fast_start=Clock::now();\n            // An exact test before the board is built: a destination we can see must now hold an enemy man,\n            // and an origin we can see must now be empty.\n            auto maybe=[&](Move m){\n                U to=bit(m.to),from=bit(m.from);\n                return !((evidence.known&to)&&!(evidence.colors[!pool.side]&to))&&!((evidence.known&from)&&(evidence.occupied&from));\n            };\n            auto children=[&](const State& s,std::vector<State>& out){\n                moves(s,s.turn,[&](Move m){\n                    if(!maybe(m))return;\n                    State child=apply(s,m);\n                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))return;\n                    out.push_back(child);\n                });\n            };\n            auto insert=[&](const State& child){\n                if(sampling){sample.offer(child);return;}\n                next.insert(child);\n                if(next.size()>pool.capacity){\n                    if(!pool.overflow_sample)throw std::runtime_error("capacity");\n                    for(const auto& state:next)sample.offer(state);\n                    decltype(next){}.swap(next);\n                    sampling=true;\n                }\n            };\n            if(pool.threads==1||pool.states.size()<8192){\n                std::vector<State> out;\n                for(const auto& s:pool.states){out.clear();children(s,out);for(const auto& child:out)insert(child);}\n            }else{\n                // Producers build and filter boards; this thread removes duplicates.\n                std::mutex gate;std::condition_variable filled,drained;std::deque<std::vector<State>> ready;\n                std::atomic<size_t> cursor{0};std::atomic<bool> abandon{false};size_t working=pool.threads;\n                std::exception_ptr failure;\n                auto produce=[&](){\n                    std::vector<State> batch;batch.reserve(4096);\n                    auto hand_over=[&](){\n                        std::unique_lock<std::mutex> lock(gate);\n                        drained.wait(lock,[&]{return ready.size()<64||abandon.load();});\n                        ready.push_back(std::move(batch));batch.clear();batch.reserve(4096);filled.notify_one();\n                    };\n                    try{\n                        for(;;){\n                            size_t begin=cursor.fetch_add(256);\n                            if(begin>=pool.states.size()||abandon.load())break;\n                            size_t end=std::min(pool.states.size(),begin+256);\n                            for(size_t i=begin;i<end;i++)children(pool.states[i],batch);\n                            if(batch.size()>=4096)hand_over();\n                        }\n                        if(!batch.empty()&&!abandon.load())hand_over();\n                    }catch(...){\n                        std::lock_guard<std::mutex> lock(gate);\n                        if(!failure)failure=std::current_exception();\n                        abandon=true;\n                    }\n                    std::lock_guard<std::mutex> lock(gate);\n                    working--;filled.notify_one();\n                };\n                std::vector<std::thread> crew;\n                for(size_t n=0;n<pool.threads;n++)crew.emplace_back(produce);\n                auto finish=[&](){\n                    {std::lock_guard<std::mutex> lock(gate);abandon=true;}\n                    drained.notify_all();\n                    for(auto& member:crew)if(member.joinable())member.join();\n                };\n                try{\n                    for(;;){\n                        std::vector<State> batch;\n                        {\n                            std::unique_lock<std::mutex> lock(gate);\n                            filled.wait(lock,[&]{return !ready.empty()||working==0;});\n                            if(ready.empty())break;\n                            batch=std::move(ready.front());ready.pop_front();drained.notify_one();\n                        }\n                        for(const auto& child:batch)insert(child);\n                    }\n                }catch(...){finish();throw;}\n                for(auto& member:crew)member.join();\n                if(failure)std::rethrow_exception(failure);\n            }\n            if(pool.verify&&!sampling){\n                // Tests only: the submitted update must give the same set.\n                auto plain_start=Clock::now();\n                double fast_took=std::chrono::duration<double>(plain_start-fast_start).count();\n                std::unordered_set<State,Hash> plain;\n                for(const auto& s:pool.states)moves(s,s.turn,[&](Move m){\n                    State child=apply(s,m);\n                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))return;\n                    plain.insert(child);\n                });\n                if(plain.size()<=pool.capacity){\n                    if(plain.size()!=next.size())throw std::runtime_error("belief update check: sizes differ");\n                    for(const auto& s:plain)if(!next.count(s))throw std::runtime_error("belief update check: boards differ");\n                    pool.verified++;\n                    if(pool.states.size()>=50000){pool.fast_seconds+=fast_took;pool.plain_seconds+=std::chrono::duration<double>(Clock::now()-plain_start).count();}\n                }\n            }\n        }else for(const auto& s:pool.states) {\n            if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});\n            else add(s,pool.pending,pool.side);\n        }\n'),
            ('struct Pool {\n',
         '// Belief repair (see prepare.py). Alters a board so that it fits the evidence; false if it cannot.\ninline bool sound(const State& s) {\n    U all=0;\n    for(int p=0;p<6;p++){if(all&s.pieces[p])return false;all|=s.pieces[p];}\n    if((s.colors[0]&s.colors[1])||(s.colors[0]|s.colors[1])!=all)return false;\n    for(bool side:{false,true})if(__builtin_popcountll(s.pieces[5]&s.colors[side])!=1)return false;\n    return !(s.pieces[0]&0xff000000000000ffULL)&&!(s.promoted&~all)&&s.halfmove<100;\n}\ntemplate<class Random> bool refit(State& s,const Evidence& evidence,bool side,bool mover,Random& random) {\n    const bool enemy=!side;\n    U extra=s.colors[side]&~evidence.ours;                       // men of ours that are gone\n    while(extra)s.erase(pop(extra));\n    if(s.colors[side]!=evidence.ours)return false;               // a man of ours the board never had\n    for(int p=0;p<6;p++)if((s.pieces[p]&evidence.ours)!=(evidence.pieces[p]&evidence.ours))return false;\n    std::array<int,6> spare{};                                   // enemy men lifted off squares we see\n    U lifted=s.colors[enemy]&evidence.known;\n    while(lifted){\n        int q=pop(lifted),kind=s.kind(q);\n        if((evidence.colors[enemy]&bit(q))&&(evidence.pieces[kind]&bit(q)))continue;\n        s.erase(q);spare[kind]++;\n    }\n    U wanted=evidence.colors[enemy]&~s.colors[enemy];\n    while(wanted){\n        int q=pop(wanted),kind=-1;\n        for(int p=0;p<6;p++)if(evidence.pieces[p]&bit(q))kind=p;\n        if(kind<0)return false;\n        if(spare[kind])spare[kind]--;\n        else{\n            U sources=s.pieces[kind]&s.colors[enemy]&~evidence.known;\n            if(!sources){\n                if(kind==5||kind==0)return false;\n                if(spare[0])spare[0]--;                          // a pawn that promoted unseen\n                else{U pawns_left=s.pieces[0]&s.colors[enemy]&~evidence.known;if(!pawns_left)return false;s.erase(pop(pawns_left));}\n            }else{\n                int skip=int(random()%unsigned(__builtin_popcountll(sources)));\n                while(skip--)sources&=sources-1;\n                s.erase(__builtin_ctzll(sources));\n            }\n        }\n        s.put(q,kind,enemy);\n    }\n    for(int kind=0;kind<6;kind++)while(spare[kind]--){           // displaced men go somewhere unseen\n        U open=~evidence.known&~s.occupied();\n        if(kind==0)open&=~0xff000000000000ffULL;\n        if(!open)return false;\n        int skip=int(random()%unsigned(__builtin_popcountll(open)));\n        while(skip--)open&=open-1;\n        s.put(__builtin_ctzll(open),kind,enemy);\n    }\n    s.ep=-1;\n    for(bool colour:{false,true}){\n        int home=colour?0:56;\n        if(!(s.pieces[5]&s.colors[colour]&bit(home+4))||(s.promoted&bit(home+4)))s.rights&=~(U(255)<<home);\n    }\n    s.rights&=s.pieces[3]&~s.promoted;\n    // As in the ordinary update: the side that just moved cannot have left its king capturable.\n    return sound(s)&&survived(s,mover)&&evidence.matches(s);\n}\nstruct Pool {\n'),
        ('            if(next.empty())throw std::runtime_error("empty");\n',
         '            if(next.empty()&&pool.repair&&!pool.states.empty()){\n                // No tracked board fits. Fit the tracked boards to what we now see rather than going blind.\n                try{\n                    std::mt19937_64 random(pool.overflow_seed^(0x9e3779b97f4a7c15ULL*(pool.repairs+1)));\n                    size_t stride=std::max<size_t>(1,pool.states.size()/40000);\n                    auto began=Clock::now();\n                    for(size_t i=0;i<pool.states.size()&&next.size()<20000;i+=stride){\n                        if((i&255)==0&&std::chrono::duration<double>(Clock::now()-began).count()>.5)break;\n                        for(int attempt=0;attempt<3;attempt++){\n                            State s=pool.states[i];\n                            if(enemy){s.turn=!s.turn;s.halfmove++;s.fullmove+=pool.side;}   // the opponent has moved\n                            if(s.turn!=(enemy?pool.side:!pool.side))break;\n                            if(refit(s,evidence,pool.side,enemy?!pool.side:pool.side,random)){next.insert(s);break;}\n                        }\n                    }\n                }catch(...){next.clear();}\n                if(!next.empty())pool.repairs++;\n            }\n            if(next.empty())throw std::runtime_error("empty");\n'),
        ('#include <mutex>\n#include <thread>\n', '#include <mutex>\n#include <random>\n#include <thread>\n'),
        ('double fast_seconds=0.,plain_seconds=0.;\n', 'double fast_seconds=0.,plain_seconds=0.;\n    bool repair=false;uint64_t repairs=0;\n'),
        # Move model: weighted belief update.
        ('#include <unordered_set>\n', '#include <cmath>\n#include <cstdio>\n#include <functional>\n#include <limits>\n#include <unordered_map>\n#include <unordered_set>\n'),
        ('struct Pool {\n', '#include "policy.hpp"\nstruct Pool {\n'),
        ('    bool repair=false;uint64_t repairs=0;\n',
         '    bool repair=false;uint64_t repairs=0;\n'
         '    // Move model (see prepare.py): one weight per board, summing to 1, while a table is loaded.\n'
         '    std::vector<float> weights;const policy::Table* table=nullptr;float mix=.1f;size_t keep=0;int last_to=-1;\n'
         '    const policy::Book* book=nullptr;   // opening book blended into the table for the first moves\n'
         '    uint64_t trims=0,weighted_updates=0,weighted_failures=0;double weighted_seconds=0.;\n'),
        ('void copy_string(const std::string& s,char* out,size_t size) {\n', r'''// Weighted update (see prepare.py). Every board carries the probability, under the move model, of the
// opponent moves that led to it; a board reached in several ways gets the sum. Returns 0 when done,
// -1 on an error, and 1 when no board fits, so that the plain update can deal with that.
int observe_weighted(Pool& pool,const char* view) {
    try{
        auto start=Clock::now();
        Evidence evidence(view,pool.side);const bool enemy=pool.started&&!pool.pending;
        const size_t n=pool.states.size();
        if(!n)return 1;
        const bool have=pool.weights.size()==n;
        const float even=1.f/float(n);
        std::unordered_map<State,float,Hash> next;next.reserve(std::min(pool.capacity,n*2)+16);
        bool trimmed=false;
        std::vector<std::pair<float,State>> dropped;
        // Keep the heaviest `limit` boards. At the end of the update the heaviest of those dropped
        // become the reserve, as the next-ranked boards do in the plain update.
        auto trim=[&](size_t limit,bool last){
            if(next.size()<=limit||!limit)return;
            std::vector<float> w;w.reserve(next.size());
            for(auto& e:next)w.push_back(e.second);
            std::nth_element(w.begin(),w.begin()+(limit-1),w.end(),std::greater<float>());
            const float cut=w[limit-1];
            float spare_cut=std::numeric_limits<float>::infinity();
            if(last&&pool.spare_limit){
                size_t upto=std::min(w.size(),limit+pool.spare_limit);
                std::nth_element(w.begin()+limit,w.begin()+(upto-1),w.end(),std::greater<float>());
                spare_cut=w[upto-1];
            }
            size_t above=0;for(auto& e:next)above+=e.second>cut;
            size_t ties=limit-above;
            for(auto it=next.begin();it!=next.end();){
                if(it->second>cut||(it->second==cut&&ties&&ties--)){++it;continue;}
                if(it->second>=spare_cut&&dropped.size()<2*pool.spare_limit)dropped.emplace_back(it->second,it->first);
                it=next.erase(it);
            }
            trimmed=true;pool.trims++;
        };
        auto insert=[&](const State& child,float w){
            next[child]+=w;
            if(next.size()>pool.capacity)trim(std::max<size_t>(1,pool.capacity/2),false);
        };
        pool.generated=0;
        if(enemy){
            auto maybe=[&](Move m){
                U to=bit(m.to),from=bit(m.from);
                return !((evidence.known&to)&&!(evidence.colors[!pool.side]&to))&&!((evidence.known&from)&&(evidence.occupied&from));
            };
            using Weighted=std::pair<State,float>;
            using Fit=std::vector<std::pair<int,State>>;
            // The boards a parent leads to that fit what we now see, each with the parent's weight times
            // the model's probability of the move (mixed with an even spread so no move is ruled out).
            auto children=[&](const State& s,float w,std::vector<Weighted>& out,Fit& fit){
                Move list[256];int count=0;
                moves(s,s.turn,[&](Move m){if(count<256)list[count++]=m;});
                fit.clear();
                for(int i=0;i<count;i++){
                    if(!maybe(list[i]))continue;
                    State child=apply(s,list[i]);
                    if(child.halfmove>=100||!survived(child,!pool.side)||!evidence.matches(child))continue;
                    fit.emplace_back(i,child);
                }
                if(fit.empty())return;
                policy::Context context(s,pool.last_to);
                float z[256],top=-1e30f,total=0.f;
                for(int i=0;i<count;i++){
                    int f[policy::SLOTS];policy::features(s,context,list[i],f);
                    z[i]=pool.table->score(f);top=std::max(top,z[i]);
                }
                for(int i=0;i<count;i++){z[i]=std::exp(z[i]-top);total+=z[i];}
                for(int i=0;i<count;i++)z[i]/=total;
                if(pool.book)if(const auto* entry=pool.book->find(s))pool.book->blend(*entry,list,count,z);
                const float scale=w*(1.f-pool.mix),floor=w*pool.mix/float(count);
                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor);
            };
            if(pool.threads<=1||n<8192){
                std::vector<Weighted> out;Fit fit;
                for(size_t i=0;i<n;i++){
                    out.clear();children(pool.states[i],have?pool.weights[i]:even,out,fit);
                    pool.generated+=out.size();
                    for(auto& e:out)insert(e.first,e.second);
                }
            }else{
                // Producers build, filter and weigh boards; this thread adds up duplicates.
                std::mutex gate;std::condition_variable filled,drained;std::deque<std::vector<Weighted>> ready;
                std::atomic<size_t> cursor{0};std::atomic<bool> abandon{false};size_t working=pool.threads;
                std::exception_ptr failure;
                auto produce=[&](){
                    std::vector<Weighted> batch;batch.reserve(4096);Fit fit;
                    auto hand_over=[&](){
                        std::unique_lock<std::mutex> lock(gate);
                        drained.wait(lock,[&]{return ready.size()<64||abandon.load();});
                        ready.push_back(std::move(batch));batch.clear();batch.reserve(4096);filled.notify_one();
                    };
                    try{
                        for(;;){
                            size_t begin=cursor.fetch_add(256);
                            if(begin>=n||abandon.load())break;
                            size_t end=std::min(n,begin+256);
                            for(size_t i=begin;i<end;i++)children(pool.states[i],have?pool.weights[i]:even,batch,fit);
                            if(batch.size()>=4096)hand_over();
                        }
                        if(!batch.empty()&&!abandon.load())hand_over();
                    }catch(...){
                        std::lock_guard<std::mutex> lock(gate);
                        if(!failure)failure=std::current_exception();
                        abandon=true;
                    }
                    std::lock_guard<std::mutex> lock(gate);
                    working--;filled.notify_one();
                };
                std::vector<std::thread> crew;
                for(size_t t=0;t<pool.threads;t++)crew.emplace_back(produce);
                auto finish=[&](){
                    {std::lock_guard<std::mutex> lock(gate);abandon=true;}
                    drained.notify_all();
                    for(auto& member:crew)if(member.joinable())member.join();
                };
                try{
                    for(;;){
                        std::vector<Weighted> batch;
                        {
                            std::unique_lock<std::mutex> lock(gate);
                            filled.wait(lock,[&]{return !ready.empty()||working==0;});
                            if(ready.empty())break;
                            batch=std::move(ready.front());ready.pop_front();drained.notify_one();
                        }
                        pool.generated+=batch.size();
                        for(auto& e:batch)insert(e.first,e.second);
                    }
                }catch(...){finish();throw;}
                for(auto& member:crew)member.join();
                if(failure)std::rethrow_exception(failure);
            }
        }else for(size_t i=0;i<n;i++){
            const State& s=pool.states[i];
            if(s.halfmove>=100||(pool.pending&&!survived(s,pool.side))||!evidence.matches(s))continue;
            insert(s,have?pool.weights[i]:even);
        }
        if(next.empty())return 1;
        if(pool.keep)trim(pool.keep,true);
        double total=0.;for(auto& e:next)total+=e.second;
        if(!(total>0.))return 1;
        std::vector<State> boards;std::vector<float> weights;boards.reserve(next.size());weights.reserve(next.size());
        for(auto& e:next){boards.push_back(e.first);weights.push_back(float(e.second/total));}
        if(trimmed&&!dropped.empty()){
            std::sort(dropped.begin(),dropped.end(),[](const auto& a,const auto& b){return a.first>b.first;});
            if(dropped.size()>pool.spare_limit)dropped.resize(pool.spare_limit);
            pool.spare_boards.clear();pool.spare_boards.reserve(dropped.size());
            for(auto& e:dropped)pool.spare_boards.push_back(e.second);
            ++pool.overflow_updates;
        }
        pool.states.swap(boards);pool.weights.swap(weights);pool.started=true;pool.pending=false;pool.error.clear();
        pool.weighted_updates++;pool.weighted_seconds+=std::chrono::duration<double>(Clock::now()-start).count();
        return 0;
    }catch(const std::exception& e){pool.error=e.what();return -1;}
}
void copy_string(const std::string& s,char* out,size_t size) {
'''),
        ('int fb_observe(void* p,const char* view,double seconds) {\n    auto& pool=*static_cast<Pool*>(p);\n',
         'int fb_observe(void* p,const char* view,double seconds) {\n    auto& pool=*static_cast<Pool*>(p);\n'
         '    // The weighted update commits only when it succeeds; anything else is left to the plain update below.\n'
         '    if(pool.table&&pool.table->ready()){int done=observe_weighted(pool,view);if(done==0)return 0;if(done<0)pool.weighted_failures++;}\n'
         '    pool.weights.clear();\n'),
        ('        Move m=parse_move(text);std::unordered_set<State,Hash> next;next.reserve(pool.states.size());\n', r'''        Move m=parse_move(text);pool.last_to=m.to;
        if(pool.weights.size()==pool.states.size()&&!pool.states.empty()){
            // Boards that our move makes identical add their weights.
            std::unordered_map<State,float,Hash> merged;merged.reserve(pool.states.size());
            for(size_t i=0;i<pool.states.size();i++){
                const auto& s=pool.states[i];
                bool legal=false;moves(s,s.turn,[&](Move a){legal|=a.from==m.from&&a.to==m.to&&a.promotion==m.promotion;});
                if(!legal)throw std::runtime_error("Inconsistent action set");
                merged[apply(s,m)]+=pool.weights[i];
            }
            std::vector<State> boards;std::vector<float> weights;boards.reserve(merged.size());weights.reserve(merged.size());
            for(auto& e:merged){boards.push_back(e.first);weights.push_back(e.second);}
            pool.states.swap(boards);pool.weights.swap(weights);pool.pending=true;return 0;
        }
        pool.weights.clear();
        std::unordered_set<State,Hash> next;next.reserve(pool.states.size());
'''),
        ('pool.states={from_fen(fen)};pool.started=false;', 'pool.states={from_fen(fen)};pool.weights.clear();pool.last_to=-1;pool.started=false;'),
        ('        if(next.empty())throw std::runtime_error("Cannot retain zero states");\n        pool.states.swap(next);return 0;\n',
         '        if(next.empty())throw std::runtime_error("Cannot retain zero states");\n'
         '        pool.weights.clear();\n'
         '        pool.states.swap(next);return 0;\n'),
    ],
    'native/runtime.hpp': [
        ('send("position fen "+fen);send("go depth 1");calls++;',
         '{static const char* command=std::getenv("FOW_EVAL_COMMAND");\n'
         '             send("position fen "+fen);send(multipv>1&&command?command:"go depth 1");calls++;}'),
    ],
    'native/adaptive.hpp': [
        ('        for(int i=0;i<2;i++){\n            evaluators.push_back(std::make_unique<Evaluator>(opt.engine,mock));',
         '        // One engine process and one expansion worker each. Submitted v7 uses two.\n'
         '        int workers=2;\n'
         '        if(const char* text=std::getenv("FOW_WORKERS"))workers=std::max(1,std::min(6,std::atoi(text)));\n'
         '        for(int i=0;i<workers;i++){\n'
         '            evaluators.push_back(std::make_unique<Evaluator>(opt.engine,mock));'),
    ],
    'native/brain.cpp': [
        ('            bot=std::make_unique<Agent>(side,opt);\n',
         '            bot=std::make_unique<Agent>(side,opt);\n'
         '            bot->belief.threads=belief_threads;bot->belief.verify=belief_verify;bot->belief.repair=belief_repair;\n'),
        ('                        if(fb_observe(&bot->belief,v.c_str(),0.)){',
         '                        // Keep fewer boards when the clock is low, so one update cannot cost a large share of it.\n'
         '                        if(belief_rate>0.)bot->belief.capacity=std::max(opt.overflow_sample,\n'
         '                            std::min(opt.capacity,size_t(belief_rate*std::max(1.,bank-(now()-started)))));\n'
         '                        if(fb_observe(&bot->belief,v.c_str(),0.)){'),
        ('m.set("beliefSeconds",elapsed);',
         'm.set("beliefSeconds",elapsed);m.set("beliefCapacity",bot->belief.capacity);m.set("beliefVerified",bot->belief.verified);m.set("beliefRepairs",bot->belief.repairs);m.set("beliefFastSeconds",bot->belief.fast_seconds);m.set("beliefPlainSeconds",bot->belief.plain_seconds);'),
        ('#include "adaptive.hpp"', '#include "adaptive.hpp"\n#include "decision_layer.hpp"'),
        ('const char* mode=std::getenv("FOW_TACTICAL32");',
         'const char* mode=std::getenv("FOW_TACTICAL32");\n'
         '        auto setting=[](const char* name,double fallback){const char* text=std::getenv(name);return text?std::stod(text):fallback;};\n'
         '        LayerOptions layer;layer.enabled=setting("FOW_LAYER",0.)>0.;\n'
         '        layer.king_scale=setting("FOW_LAYER_KING",1.);layer.attack_scale=setting("FOW_LAYER_ATTACK",1.);\n'
         '        layer.hang_scale=setting("FOW_LAYER_HANG",1.);layer.gap=setting("FOW_LAYER_GAP",.02);\n'
         '        layer.expose_scale=setting("FOW_LAYER_EXPOSE",0.);\n'
         '        layer.see_scale=setting("FOW_LAYER_SEE",0.);layer.see_turns=size_t(setting("FOW_LAYER_SEE_TURNS",0.));\n'
         '        layer.hide_scale=setting("FOW_LAYER_HIDE",0.);layer.hide_turns=size_t(setting("FOW_LAYER_HIDE_TURNS",0.));\n'
         '        const double search_cap=setting("FOW_SEARCH_CAP",1.),early_cap=setting("FOW_SEARCH_CAP_EARLY",search_cap);\n'
         '        const double mid_cap=setting("FOW_SEARCH_CAP_MID",search_cap);\n'
         '        const size_t early_turns=size_t(setting("FOW_SEARCH_EARLY_TURNS",0.)),mid_turns=size_t(setting("FOW_SEARCH_MID_TURNS",0.));\n'
         '        const size_t roots_early=size_t(setting("FOW_ROOTS_EARLY",0.)),roots_mid=size_t(setting("FOW_ROOTS_MID",0.));\n'
         '        const double expand_pause=setting("FOW_EXPAND_PAUSE",0.);\n'
         '        const size_t max_nodes=size_t(setting("FOW_MAX_NODES",0.)),max_rss_mib=size_t(setting("FOW_MAX_RSS_MIB",0.));\n'
         '        const double leaf_see=setting("FOW_LEAF_SEE",0.),leaf_hide=setting("FOW_LEAF_HIDE",0.);\n'
         '        const double pause_cap=setting("FOW_EXPAND_PAUSE_CAP",.005),solve_tail=setting("FOW_SOLVE_TAIL",0.);\n'
         '        const double adaptive_base=setting("FOW_ADAPTIVE_BASE",0.),adaptive_hold=setting("FOW_ADAPTIVE_HOLD",.4);\n'
         '        // Clock guard for long searches: above the one-second base, a search may use at most\n'
         '        // (bank - FOW_CLOCK_RESERVE) / FOW_CLOCK_SHARE seconds, so long thinking stops as the bank drains.\n'
         '        const double clock_reserve=setting("FOW_CLOCK_RESERVE",0.),clock_share=setting("FOW_CLOCK_SHARE",0.);\n'
         '        const bool budget_from_start=setting("FOW_BUDGET_FROM_START",0.)>0.,hold_choice=setting("FOW_HOLD_CHOICE",0.)>0.;\n'
         '        const char* truth_text=std::getenv("FOW_TRUTH_FILE");const std::string truth_file=truth_text?truth_text:"";\n'
         '        const double truth_share=setting("FOW_TRUTH_SHARE",0.),truth_mass=setting("FOW_TRUTH_MASS",1.);\n'
         '        const size_t roots_on_cap=size_t(setting("FOW_ROOTS_ON_CAP",0.)),roots_off_cap=size_t(setting("FOW_ROOTS_OFF_CAP",0.));\n'
         '        const double roots_off_ratio=setting("FOW_ROOTS_OFF_RATIO",0.);\n'
         '        const double truth_boost=setting("FOW_TRUTH_BOOST",1.);\n'
         '        const double like_temp=setting("FOW_LIKE_TEMP",.1),like_memory=setting("FOW_LIKE_MEMORY",.5);\n'
         '        const size_t belief_threads=size_t(setting("FOW_BELIEF_THREADS",0.));const double belief_rate=setting("FOW_BELIEF_RATE",0.);\n'
         '        const bool belief_verify=setting("FOW_BELIEF_VERIFY",0.)>0.;\n'
         '        const bool belief_repair=setting("FOW_BELIEF_REPAIR",0.)>0.;\n'
         '        const double prior_reach=setting("FOW_PRIOR_REACH",.5),prior_like=setting("FOW_PRIOR_LIKE",0.);\n'
         '        const double selector_mix=setting("FOW_SELECTOR_MIX",0.);\n'
         '        const double frontier_seconds=setting("FOW_FRONTIER",0.);\n'
         '        const double king_watch=setting("FOW_KING_WATCH",1.);const size_t king_extra=size_t(setting("FOW_KING_EXTRA",0.));\n'
         '        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n'
         '        const int final_rule=int(setting("FOW_FINAL_RULE",0.));const double final_floor=setting("FOW_FINAL_FLOOR",.2);\n'
         '        const size_t ensemble=std::max(size_t(1),size_t(setting("FOW_ENSEMBLE",1.)));\n'
         '        const char* root_log_text=std::getenv("FOW_ROOT_LOG");const std::string root_log=root_log_text?root_log_text:"";\n'
         '        const double scan_share=setting("FOW_SCAN_SHARE",0.);\n'
         '        const size_t scan_limit=size_t(setting("FOW_SCAN_LIMIT",4000.)),scan_keep=size_t(setting("FOW_SCAN_KEEP",64.)),scan_top=size_t(setting("FOW_SCAN_TOP",32.));\n'
         '        Vec board_weights;\n'
         '        if(const char* text=std::getenv("FOW_BOARD_MODEL")){std::istringstream in(text);std::string item;while(std::getline(in,item,\',\'))board_weights.push_back(std::stod(item));}\n'
         '        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));const double batch_factor=setting("FOW_EXPAND_BATCH_FACTOR",0.);\n'
         '        auto guarded=[&](double limit,double bank){\n'
         '            if(clock_share<=0.||limit<=1.)return limit;\n'
         '            return std::max(1.,std::min(limit,(bank-clock_reserve)/clock_share));\n'
         '        };'),
        ('bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;',
         'bot->search->sampler_client=model.get();bot->search->tactical_enabled=tactical;\n'
         '                        {size_t roots=seq<=early_turns?roots_early:seq<=mid_turns?roots_mid:0;\n'
         '                         bot->search->min_worlds=roots?roots:opt.worlds;}\n'
         '                        bot->search->expand_pause=expand_pause;bot->search->max_nodes=max_nodes;bot->search->max_rss_mib=max_rss_mib;\n'
         '                        bot->search->leaf_see=leaf_see;bot->search->leaf_hide=leaf_hide;\n'
         '                        bot->search->expand_pause_cap=pause_cap;bot->search->solve_tail=solve_tail;\n'
         '                        bot->search->adaptive_base=seq<=early_turns||seq<=mid_turns?adaptive_base:0.;\n'
         '                        bot->search->adaptive_hold=adaptive_hold;bot->search->budget_from_start=budget_from_start;bot->search->hold_choice=hold_choice;\n'
         '                        bot->search->truth_file=truth_file;bot->search->truth_share=truth_share;bot->search->truth_mass=truth_mass;\n'
         '                        bot->search->roots_on_cap=roots_on_cap;bot->search->roots_off_cap=roots_off_cap;bot->search->roots_off_ratio=roots_off_ratio;\n'
         '                        bot->search->batch_limit=batch_limit;bot->search->batch_factor=batch_factor;bot->search->truth_boost=truth_boost;\n'
         '                        bot->search->like_temp=like_temp;bot->search->like_memory=like_memory;bot->search->prior_reach=prior_reach;bot->search->prior_like=prior_like;bot->search->selector_mix=selector_mix;bot->search->frontier_seconds=frontier_seconds;bot->search->king_watch=king_watch;bot->search->king_extra=king_extra;bot->search->leaf_silent=leaf_silent;bot->search->final_rule=final_rule;bot->search->final_floor=final_floor;bot->search->root_log=root_log;bot->search->board_weights=board_weights;'),
        ('std::min(1.,std::max(.01,(bank-elapsed-.5)/2))',
         'std::min(guarded(seq<=early_turns?early_cap:seq<=mid_turns?mid_cap:search_cap,belief_rate>0.?bank-elapsed:bank),std::max(.01,(bank-elapsed-.5)/2))'),
        ('}catch(const Deadline&){bot->reset_search();}\n                }',
         '}catch(const Deadline&){bot->reset_search();}\n                }\n'
         '                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){\n'
         '                    layer.sampled_belief=bot->belief.overflow_updates>0;\n'
         '                    auto found=decision_layer(bot->belief.states,side,bot->search->root_actions,bot->search->root_values,\n'
         '                                              bot->search->root_choice,seq,layer,\n'
         '                                              std::max(now()+.02,std::min(deadline-.05,now()+.25)));\n'
         '                    m.set("layerSearchedScore",found.searched_score);m.set("layerBestScore",found.best_score);\n'
         '                    m.set("layerSearchedValue",found.searched_value);m.set("layerBestValue",found.best_value);\n'
         '                    m.set("ownRiskSearched",found.searched_loss);m.set("ownRiskBest",found.best_loss);\n'
         '                    m.set("ownRiskLeast",found.least_loss);m.set("ownRiskSafeMoves",found.safe_actions);\n'
         '                    m.set("attackSearched",found.searched_attack);m.set("attackBest",found.best_attack);\n'
         '                    m.set("attackBestHang",found.best_hang);m.set("layerBoards",found.boards);\n'
         '                    m.set("exposureSearched",found.searched_exposure);m.set("exposureBest",found.best_exposure);\n'
         '                    m.set("seenSearched",found.searched_seen);m.set("seenBest",found.best_seen);\n'
         '                    m.set("shownSearched",found.searched_shown);m.set("shownBest",found.best_shown);\n'
         '                    m.set("layerValueSpread",found.value_spread);m.set("layerSearchedRank",found.searched_rank);\n'
         '                    m.set("layerDistinctValues",found.distinct_values);\n'
         '                    m.set("legalMoves",found.actions);m.flag("layerOverride",found.overridden);\n'
         '                    if(found.overridden){m.text("layerSearchedMove",choice);choice=uci(found.move);}\n'
         '                }'),
        # Independent searches.
        ('        bool empty=false;\n',
         '        bool empty=false;\n'
         '        // Independent extra searches (FOW_ENSEMBLE > 1): each has its own tree and history table.\n'
         '        std::vector<std::string> event_log;\n'
         '        struct Extra {std::unique_ptr<Recall> recall;std::unique_ptr<Search> search;Hist history=0;size_t seen=0;};\n'
         '        std::vector<Extra> extras(bot&&role=="candidate"?ensemble-1:0);\n'
         '        auto renew=[&](Extra& x){\n'
         '            x.search.reset();x.recall=std::make_unique<Recall>();x.history=0;x.seen=0;\n'
         '            x.search=std::make_unique<Search>(side,*x.recall,bot->evaluators,bot->rng,opt.worlds);\n'
         '            x.search->paper_v2=opt.paper_v2;x.search->king_sampling=opt.king_roots;x.search->threat_search=opt.threat_search;\n'
         '        };\n'
         '        for(auto& x:extras)renew(x);\n'),
        ('            if(actual!="-"){\n',
         '            if(actual!="-"){\n'
         '                event_log.push_back("a:"+actual);\n'),
        ('                    bot->history=bot->recall.append(bot->history,"o:"+v);\n',
         '                    bot->history=bot->recall.append(bot->history,"o:"+v);\n'
         '                    event_log.push_back("o:"+v);\n'),
        ('empty=false;auto gen=bot->search->generation;bot->reset_search();bot->search->generation=gen;',
         'empty=false;auto gen=bot->search->generation;bot->reset_search();bot->search->generation=gen;\n'
         '                        for(auto& x:extras)renew(x);'),
        ('                        auto result=bot->search->solve(bot->belief,bot->history,std::min(guarded(seq<=early_turns?early_cap:seq<=mid_turns?mid_cap:search_cap,belief_rate>0.?bank-elapsed:bank),std::max(.01,(bank-elapsed-.5)/2)),\n'
         '                                                      rounds,!rounds,deadline);\n'
         '                        choice=uci(result.first);m=std::move(result.second);',
         '                        const double whole=std::min(guarded(seq<=early_turns?early_cap:seq<=mid_turns?mid_cap:search_cap,belief_rate>0.?bank-elapsed:bank),std::max(.01,(bank-elapsed-.5)/2));\n'
         '                        const double part=prefix?whole:whole/double(extras.size()+1);\n'
         '                        auto result=bot->search->solve(bot->belief,bot->history,part,rounds,!rounds,deadline);\n'
         '                        choice=uci(result.first);m=std::move(result.second);\n'
         '                        if(!extras.empty()&&!prefix){\n'
         '                            // The other trees search the same position from their own board samples; the move with the\n'
         '                            // most weight in the summed averaged strategies is played.\n'
         '                            Vec combined=bot->search->root_mean;std::string picks=choice;bool agree=true;\n'
         '                            for(auto& x:extras){\n'
         '                                try{\n'
         '                                    while(x.seen<event_log.size())x.history=x.recall->append(x.history,event_log[x.seen++]);\n'
         '                                    x.search->copy_settings(*bot->search);\n'
         '                                    auto more=x.search->solve(bot->belief,x.history,part,rounds,!rounds,deadline);\n'
         '                                    std::string pick=uci(more.first);picks+=","+pick;agree=agree&&pick==choice;\n'
         '                                    const Vec& mean=x.search->root_mean;\n'
         '                                    if(mean.size()==combined.size())for(size_t a=0;a<mean.size();a++)combined[a]+=mean[a];\n'
         '                                }catch(const Deadline&){renew(x);}\n'
         '                            }\n'
         '                            if(!combined.empty()&&combined.size()==bot->search->root_actions.size()){\n'
         '                                size_t best=size_t(std::max_element(combined.begin(),combined.end())-combined.begin());\n'
         '                                choice=uci(bot->search->root_actions[best]);\n'
         '                            }\n'
         '                            m.set("ensemble",extras.size()+1);m.text("ensemblePicks",picks);m.flag("ensembleAgree",agree);\n'
         '                        }'),
        # Board-model scan budget.
        ('                        const double part=prefix?whole:whole/double(extras.size()+1);\n',
         '                        const double part=prefix?whole:whole/double(extras.size()+1);\n'
         '                        bot->search->scan_seconds=prefix?0.:scan_share*part;bot->search->scan_limit=scan_limit;bot->search->scan_keep=scan_keep;bot->search->scan_top=scan_top;\n'),
        # Move model: table, settings and counters.
        ('        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));', r'''        // Move model (see prepare.py). Relative FOW_POLICY_FILE and FOW_BOOK_FILE are looked up from the package folder.
        static policy::Table move_table;static policy::Book move_book;
        auto packaged=[](std::string path){
            if(!path.empty()&&path[0]!='/'){
                char self[4096];ssize_t got=readlink("/proc/self/exe",self,sizeof(self)-1);
                if(got>0){
                    std::string exe(self,size_t(got));auto bin=exe.rfind('/');
                    auto root=bin==std::string::npos||bin==0?std::string::npos:exe.rfind('/',bin-1);
                    if(root!=std::string::npos)path=exe.substr(0,root+1)+path;
                }
            }
            return path;
        };
        if(const char* text=std::getenv("FOW_POLICY_FILE")){
            std::string path=packaged(text);
            if(!path.empty()&&!move_table.load(path))std::cerr<<"brain: move model not loaded from "<<path<<"; playing without it"<<std::endl;
        }
        if(const char* text=std::getenv("FOW_BOOK_FILE")){
            std::string path=packaged(text);
            if(!path.empty()&&!move_book.load(path))std::cerr<<"brain: opening book not loaded from "<<path<<"; playing without it"<<std::endl;
            move_book.cap=float(setting("FOW_BOOK_CAP",.8));
        }
        const double policy_mix=setting("FOW_POLICY_MIX",.1);
        const size_t belief_keep=size_t(setting("FOW_BELIEF_KEEP",0.)),weight_roots=size_t(setting("FOW_WEIGHT_ROOTS",256.)),weight_top=size_t(setting("FOW_WEIGHT_TOP",0.));
        // Hybrid (FOW_WEIGHT_HYBRID=1): keep v9's carried boards and their engine plausibility, add the boards drawn by weight, and give
        // FOW_PRIOR_WEIGHT of the prior to those in proportion to the weight each stands for.
        const bool weight_hybrid=setting("FOW_WEIGHT_HYBRID",0.)>0.;const double prior_weight=setting("FOW_PRIOR_WEIGHT",0.);
        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));'''),
        ('            bot->belief.threads=belief_threads;bot->belief.verify=belief_verify;bot->belief.repair=belief_repair;\n',
         '            bot->belief.threads=belief_threads;bot->belief.verify=belief_verify;bot->belief.repair=belief_repair;\n'
         '            if(move_table.ready()&&role=="candidate"){bot->belief.table=&move_table;bot->belief.mix=float(policy_mix);bot->belief.keep=belief_keep;if(move_book.ready())bot->belief.book=&move_book;}\n'),
        ('bot->search->root_log=root_log;bot->search->board_weights=board_weights;\n',
         'bot->search->root_log=root_log;bot->search->board_weights=board_weights;bot->search->weight_roots=weight_roots;bot->search->weight_top=weight_top;bot->search->weight_hybrid=weight_hybrid;bot->search->prior_weight=prior_weight;\n'),
        ('empty=true;bot->belief.states.clear();', 'empty=true;bot->belief.states.clear();bot->belief.weights.clear();'),
        ('empty=false;auto gen=bot->search->generation;', 'empty=false;bot->belief.weights.clear();auto gen=bot->search->generation;'),
        ('m.set("beliefSeconds",elapsed);',
         'm.set("beliefSeconds",elapsed);m.set("beliefTrims",bot->belief.trims);m.set("beliefWeightedSeconds",bot->belief.weighted_seconds);m.set("beliefWeightedFailures",bot->belief.weighted_failures);'),
        # King check (see the search.hpp edits): log each turn, and with FOW_KING_CHECK=1 replace a move whose risk the search understated.
        ('        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));',
         '        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n'
         '        // FOW_KING_AVERSION: extra cost per unit chance of losing the king at once. FOW_KING_PESSIMIST=1: that chance is the\n'
         '        // larger of the whole-belief share and the share on the search boards (in games the first ran at about half the true rate).\n'
         '        const double king_aversion=setting("FOW_KING_AVERSION",0.);const bool king_pessimist=setting("FOW_KING_PESSIMIST",0.)>0.;\n'
         '        const size_t batch_limit=size_t(setting("FOW_EXPAND_BATCH",0.));'),
        ('                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){\n', r'''                if(!empty && !prefix && choice!="-" && !bot->search->root_actions.empty()
                   && bot->belief.weights.size()==bot->belief.states.size() && bot->search->root_king_sample.size()==bot->search->root_actions.size()
                   && bot->search->root_values.size()==bot->search->root_actions.size()){
                    // King check. The search sees a move lose the king only on the boards it drew. Over every
                    // compatible board, by weight, the same event is measured exactly; a move's value is then
                    // re-read as (chance of losing the king at once) * -1 + (the rest) * (the search's value on
                    // the boards where the king survives).
                    try{
                    const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
                    const Vec& sample=bot->search->root_king_sample;size_t scanned=0;
                    const double check_start=now();
                    Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);
                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};
                    auto reread=[&](size_t a){
                        double rest=std::max(-1.,std::min(1.,(value[a]+sample[a])/std::max(1e-6,1.-sample[a])));
                        return -risk(a)+(1.-risk(a))*rest-king_aversion*risk(a);
                    };
                    size_t searched=bot->search->root_choice,best=searched;
                    if(searched<actions.size()&&scanned){
                        double least=1.;for(double x:whole)least=std::min(least,x);
                        for(size_t a=0;a<actions.size();a++)if(reread(a)>reread(best))best=a;
                        const bool understated=whole[searched]-sample[searched]>=king_gap;
                        // As first tested: only when the search understated the chance. With aversion or the pessimistic
                        // reading: whenever the searched move carries a real chance and a safer move re-reads better.
                        const bool plain_rule=king_aversion<=0.&&!king_pessimist;
                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+king_gap
                            &&(plain_rule?understated:(risk(searched)>=king_gap&&risk(best)<risk(searched)));
                        m.set("kingRiskUsed",risk(searched));m.set("kingRiskBestUsed",risk(best));
                        m.set("kingRiskWhole",whole[searched]);m.set("kingRiskSample",sample[searched]);m.set("kingRiskLeast",least);
                        m.set("kingRiskBestWhole",whole[best]);m.set("kingValueSearched",value[searched]);m.set("kingRereadSearched",reread(searched));
                        m.set("kingRereadBest",reread(best));m.set("kingScanned",scanned);m.set("kingCheckSeconds",now()-check_start);
                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);
                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}
                    }
                    }catch(const std::exception&){m.flag("kingCheckFailed",true);}   // the searched move stands
                }
                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){
'''),
    ],
}


# Engine values in the belief update (see the notes at the top).
EDITS['native/belief.cpp'] += [
    ('    uint64_t trims=0,weighted_updates=0,weighted_failures=0;double weighted_seconds=0.;\n',
     '    uint64_t trims=0,weighted_updates=0,weighted_failures=0;double weighted_seconds=0.;\n'
     '    // Engine values for the heaviest boards (see prepare.py): one caller per engine process. Each fills the engine\'s\n'
     '    // value of every legal move of a board from the mover\'s side, or returns false to leave the board to the table.\n'
     '#define FOW_ENGINE_BELIEF 1\n'
     '    std::vector<std::function<bool(const State&,const std::vector<Move>&,std::vector<float>&)>> engines;\n'
     '    size_t engine_top=0;double engine_seconds=.8;float engine_terms[4]={0.f,0.f,0.f,0.f};\n'
     '    uint64_t engine_parents=0,engine_failures=0,engine_last=0;double engine_time=0.;\n'),
    ('            using Fit=std::vector<std::pair<int,State>>;\n'
     '            // The boards a parent leads to that fit what we now see, each with the parent\'s weight times\n',
     r"""            using Fit=std::vector<std::pair<int,State>>;
            // Engine values: for the heaviest boards that still fit, the engine's value of each opponent move joins the table.
            std::vector<std::vector<float>> refined;
            pool.engine_last=0;
            if(pool.engine_top&&!pool.engines.empty()){
                auto began=Clock::now();
                refined.resize(n);
                std::vector<uint32_t> order(n);
                for(size_t i=0;i<n;i++)order[i]=uint32_t(i);
                if(have)std::sort(order.begin(),order.end(),[&](uint32_t a,uint32_t b){return pool.weights[a]>pool.weights[b];});
                std::atomic<size_t> turn{0};std::atomic<uint64_t> done{0},failed{0};
                const double allowed=pool.engine_seconds;
                auto work=[&](size_t e){
                    std::vector<Move> list;std::vector<float> v;
                    for(;;){
                        size_t k=turn.fetch_add(1);
                        if(k>=n||done.load()>=pool.engine_top||std::chrono::duration<double>(Clock::now()-began).count()>=allowed)break;
                        const State& s=pool.states[order[k]];
                        list.clear();bool fits=false;
                        moves(s,s.turn,[&](Move m){
                            list.push_back(m);
                            if(fits||!maybe(m))return;
                            State child=apply(s,m);
                            fits=child.halfmove<100&&survived(child,!pool.side)&&evidence.matches(child);
                        });
                        if(!fits||list.size()<2||list.size()>256)continue;
                        try{
                            v.clear();
                            if(pool.engines[e](s,list,v)&&v.size()==list.size()){refined[order[k]]=v;done++;}
                            else failed++;
                        }catch(...){failed++;}
                    }
                };
                std::vector<std::thread> crew;
                for(size_t e=1;e<pool.engines.size();e++)crew.emplace_back(work,e);
                work(0);
                for(auto& member:crew)member.join();
                pool.engine_last=done.load();pool.engine_parents+=done.load();pool.engine_failures+=failed.load();
                pool.engine_time+=std::chrono::duration<double>(Clock::now()-began).count();
            }
            // The boards a parent leads to that fit what we now see, each with the parent's weight times
"""),
    ('                for(int i=0;i<count;i++){\n'
     '                    int f[policy::SLOTS];policy::features(s,context,list[i],f);\n'
     '                    z[i]=pool.table->score(f);top=std::max(top,z[i]);\n'
     '                }\n',
     r"""                const std::vector<float>* engine=nullptr;
                if(!refined.empty()){
                    const size_t at=size_t(&s-pool.states.data());
                    if(at<refined.size()&&refined[at].size()==size_t(count))engine=&refined[at];
                }
                float best=-2.f;
                if(engine)for(int i=0;i<count;i++)best=std::max(best,(*engine)[i]);
                for(int i=0;i<count;i++){
                    int f[policy::SLOTS];policy::features(s,context,list[i],f);
                    z[i]=pool.table->score(f);
                    if(engine){
                        const float v=(*engine)[i];
                        z[i]+=pool.engine_terms[0]*v+pool.engine_terms[1]*std::min(best-v,.3f)
                             +pool.engine_terms[2]*(v>=best-1e-6f?1.f:0.f)+pool.engine_terms[3]*(v>=best-.03f?1.f:0.f);
                    }
                    top=std::max(top,z[i]);
                }
"""),
]
EDITS['native/brain.cpp'] += [
    ('        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n',
     '        // Engine values in the belief update (see prepare.py).\n'
     '        const size_t engine_top=size_t(setting("FOW_ENGINE_TOP",0.));const double engine_seconds=setting("FOW_ENGINE_SECONDS",.8);\n'
     '        float engine_terms[4]={1.41f,-3.98f,.01f,.18f};\n'
     '        if(const char* text=std::getenv("FOW_ENGINE_TERMS")){\n'
     '            std::istringstream parts(text);std::string part;int k=0;\n'
     '            while(k<4&&std::getline(parts,part,\',\'))engine_terms[k++]=std::stof(part);\n'
     '        }\n'
     '        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n'),
    ('bot->belief.keep=belief_keep;if(move_book.ready())bot->belief.book=&move_book;}\n',
     r"""bot->belief.keep=belief_keep;if(move_book.ready())bot->belief.book=&move_book;}
            if(move_table.ready()&&role=="candidate"&&engine_top>0){
                bot->belief.engine_top=engine_top;bot->belief.engine_seconds=engine_seconds;
                for(int k=0;k<4;k++)bot->belief.engine_terms[k]=engine_terms[k];
                Agent* agent=bot.get();
                for(size_t e=0;e<bot->evaluators.size();e++)
                    bot->belief.engines.push_back([agent,e](const State& s,const std::vector<Move>& list,std::vector<float>& out){
                        // The mover is the opponent. A board on which it could take our king is left to the table.
                        U king=s.pieces[5]&s.colors[!s.turn];
                        if(!king||attacked(s,__builtin_ctzll(king),s.turn))return false;
                        std::vector<State> boards;boards.reserve(list.size());
                        for(const Move& m:list)boards.push_back(apply(s,m));
                        Vec values=agent->evaluators[e]->children(s,list,boards,now()+.25);
                        const double sign=s.turn?1.:-1.;
                        out.resize(values.size());
                        for(size_t i=0;i<values.size();i++)out[i]=float(sign*values[i]);
                        return true;
                    });
            }
"""),
    ('m.set("beliefWeightedFailures",bot->belief.weighted_failures);',
     'm.set("beliefWeightedFailures",bot->belief.weighted_failures);'
     'm.set("engineBoards",bot->belief.engine_last);m.set("engineBoardsAll",bot->belief.engine_parents);'
     'm.set("engineFailures",bot->belief.engine_failures);m.set("engineSeconds",bot->belief.engine_time);'),
]


# Deep check on the heaviest boards (see the notes at the top).
EDITS['native/runtime.hpp'] += [
    ('    uint64_t calls=0,castle_fallbacks=0;\n',
     r"""    uint64_t calls=0,castle_fallbacks=0;
    // Deep check: a fixed-depth search of one position; its value for White in the units of the leaf values.
    std::optional<double> deep(const State& state,int depth,double deadline) {
        check_time(deadline);
        if(pid<0)start(deadline);
        try{
            send("setoption name MultiPV value 1");
            std::string fen=to_fen(state);fen.erase(std::remove(fen.begin(),fen.end(),'~'),fen.end());
            send("position fen "+fen);send("go depth "+std::to_string(depth));calls++;
            std::optional<double> score;
            while(true){
                auto line=read_line(deadline);
                if(line.rfind("bestmove ",0)==0)break;
                if(line.rfind("info ",0)!=0)continue;
                std::istringstream in(line);std::string token;
                while(in>>token)if(token=="score"){
                    std::string kind;int v;in>>kind>>v;
                    if(kind=="cp")score=v;
                    if(kind=="mate")score=v>0?100000.:-100000.;
                    break;
                }
            }
            if(!score)return {};
            return std::tanh(*score*(state.turn?1:-1)/600.);
        }catch(...){shutdown();throw;}
    }
"""),
]
EDITS['native/brain.cpp'] += [
    ('        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n',
     '        // Deep check on the heaviest boards (see prepare.py).\n'
     '        const int deep_depth=int(setting("FOW_DEEP_DEPTH",0.));\n'
     '        const size_t deep_moves=size_t(setting("FOW_DEEP_MOVES",4.)),deep_boards=size_t(setting("FOW_DEEP_BOARDS",16.));\n'
     '        const double deep_seconds=setting("FOW_DEEP_SECONDS",1.),deep_blend=setting("FOW_DEEP_BLEND",.5),deep_gap=setting("FOW_DEEP_GAP",.03);\n'
     '        const size_t deep_scan=size_t(setting("FOW_DEEP_SCAN",0.)),deep_scan_boards=size_t(setting("FOW_DEEP_SCAN_BOARDS",8.));\n'
     '        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));\n'
     '        const double king_check=setting("FOW_KING_CHECK",0.),king_gap=setting("FOW_KING_GAP",.02);\n'),
    ('                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){\n',
     r"""                if(deep_depth>0 && !empty && !prefix && choice!="-" && bot->search->root_actions.size()>1
                   && bot->search->root_values.size()==bot->search->root_actions.size() && !bot->belief.states.empty() && now()<deadline-.4){
                    // Deep check. The search looks about two plies ahead on each board; here its best few moves are
                    // searched by the engine to a fixed depth on the heaviest boards, as if both sides saw everything.
                    try{
                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
                        const double began=now(),stop=std::min(deadline-.25,began+deep_seconds);
                        std::vector<size_t> order(actions.size());
                        for(size_t a=0;a<order.size();a++)order[a]=a;
                        std::sort(order.begin(),order.end(),[&](size_t a,size_t b){return value[a]>value[b];});
                        size_t chosen=actions.size();
                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;
                        std::vector<size_t> picks;
                        if(chosen<actions.size())picks.push_back(chosen);
                        for(size_t a:order){if(picks.size()>=std::max<size_t>(2,deep_moves))break;if(a!=chosen)picks.push_back(a);}
                        const auto& states=bot->belief.states;const auto& weights=bot->belief.weights;
                        const bool weighted=weights.size()==states.size();
                        const size_t take=std::min(states.size(),std::max<size_t>(1,deep_boards));
                        std::vector<size_t> boards(states.size());
                        for(size_t i=0;i<boards.size();i++)boards[i]=i;
                        if(weighted&&take<boards.size())
                            std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});
                        const double mine=side?1.:-1.;
                        size_t scanned_moves=0;
                        if(deep_scan>0&&now()<stop-.2){
                            // Scan: every legal move at a small depth on the few heaviest boards, so that a move the search
                            // undervalues (it looks two plies ahead) can still become a candidate.
                            const size_t few=std::min(take,std::max<size_t>(1,deep_scan_boards));
                            const double scan_stop=std::min(stop-.15,began+.4*deep_seconds);
                            std::vector<std::vector<double>> seen(few,std::vector<double>(actions.size(),-2.));
                            std::vector<std::pair<size_t,size_t>> asks;std::vector<State> asked;
                            for(size_t b=0;b<few;b++){
                                const State& s=states[boards[b]];
                                for(size_t a=0;a<actions.size();a++){
                                    const Move wanted=actions[a];bool legal=false;
                                    moves(s,s.turn,[&](Move x){legal|=x.from==wanted.from&&x.to==wanted.to&&x.promotion==wanted.promotion;});
                                    if(!legal)continue;
                                    State child=apply(s,wanted);
                                    if(!(child.pieces[5]&child.colors[!side])){seen[b][a]=1.;continue;}
                                    if(auto over=terminal(child)){seen[b][a]=mine*(*over);continue;}
                                    asks.emplace_back(b,a);asked.push_back(child);
                                }
                            }
                            std::atomic<size_t> at{0};std::atomic<bool> cut{false};
                            auto scan=[&](size_t e){
                                for(;;){
                                    size_t j=at.fetch_add(1);
                                    if(j>=asks.size())break;
                                    if(now()>=scan_stop){cut=true;break;}
                                    try{
                                        if(auto v=bot->evaluators[e]->deep(asked[j],deep_scan_depth,scan_stop))seen[asks[j].first][asks[j].second]=mine*(*v);
                                    }catch(...){cut=true;}
                                }
                            };
                            std::vector<std::thread> scouts;
                            for(size_t e=1;e<bot->evaluators.size();e++)scouts.emplace_back(scan,e);
                            scan(0);
                            for(auto& member:scouts)member.join();
                            if(!cut.load()){
                                // Mean over the scanned boards, by weight; a move unknown on any of them is left out.
                                std::vector<std::pair<double,size_t>> ranked;
                                for(size_t a=0;a<actions.size();a++){
                                    double sum=0.,mass=0.;bool whole=true;
                                    for(size_t b=0;b<few;b++){
                                        if(seen[b][a]<-1.5){whole=false;break;}
                                        const double w=weighted?double(weights[boards[b]]):1.;
                                        sum+=w*seen[b][a];mass+=w;
                                    }
                                    if(whole&&mass>0.)ranked.emplace_back(sum/mass,a);
                                }
                                std::sort(ranked.begin(),ranked.end(),[](const auto& x,const auto& y){return x.first>y.first;});
                                for(auto& entry:ranked){
                                    if(scanned_moves>=deep_scan)break;
                                    if(std::find(picks.begin(),picks.end(),entry.second)!=picks.end())continue;
                                    picks.push_back(entry.second);scanned_moves++;
                                }
                            }
                        }
                        m.set("deepScanMoves",scanned_moves);
                        boards.resize(take);
                        // One row per board, one entry per candidate: its value for us on that board, once known.
                        struct Cell{State child;double result=0.;bool known=false,ask=false;};
                        std::vector<std::vector<Cell>> cells(boards.size(),std::vector<Cell>(picks.size()));
                        std::vector<std::pair<size_t,size_t>> jobs;
                        for(size_t b=0;b<boards.size();b++){
                            const State& s=states[boards[b]];
                            for(size_t k=0;k<picks.size();k++){
                                const Move wanted=actions[picks[k]];bool legal=false;
                                moves(s,s.turn,[&](Move x){legal|=x.from==wanted.from&&x.to==wanted.to&&x.promotion==wanted.promotion;});
                                if(!legal)continue;
                                Cell& cell=cells[b][k];cell.child=apply(s,wanted);
                                if(!(cell.child.pieces[5]&cell.child.colors[!side])){cell.result=1.;cell.known=true;continue;}
                                if(auto over=terminal(cell.child)){cell.result=mine*(*over);cell.known=true;continue;}
                                cell.ask=true;jobs.emplace_back(b,k);
                            }
                        }
                        std::atomic<size_t> turn{0};
                        auto work=[&](size_t e){
                            for(;;){
                                size_t j=turn.fetch_add(1);
                                if(j>=jobs.size()||now()>=stop)break;
                                Cell& cell=cells[jobs[j].first][jobs[j].second];
                                try{
                                    if(auto v=bot->evaluators[e]->deep(cell.child,deep_depth,stop)){cell.result=mine*(*v);cell.known=true;}
                                }catch(...){}
                            }
                        };
                        std::vector<std::thread> crew;
                        for(size_t e=1;e<bot->evaluators.size();e++)crew.emplace_back(work,e);
                        work(0);
                        for(auto& member:crew)member.join();
                        // Only boards finished for every candidate count, so that the candidates are compared on the same boards.
                        Vec deep(picks.size(),0.);double mass=0.;size_t used=0;
                        for(size_t b=0;b<boards.size();b++){
                            bool complete=true;
                            for(size_t k=0;k<picks.size();k++)complete=complete&&cells[b][k].known;
                            if(!complete)continue;
                            const double w=weighted?double(weights[boards[b]]):1.;
                            for(size_t k=0;k<picks.size();k++)deep[k]+=w*cells[b][k].result;
                            mass+=w;used++;
                        }
                        m.set("deepBoards",used);m.set("deepJobs",jobs.size());m.set("deepSeconds",now()-began);
                        if(mass>0.&&chosen<actions.size()){
                            for(auto& x:deep)x/=mass;
                            auto blend=[&](size_t k){return (1.-deep_blend)*value[picks[k]]+deep_blend*deep[k];};
                            size_t best=0;
                            for(size_t k=1;k<picks.size();k++)if(blend(k)>blend(best))best=k;
                            m.set("deepChosen",deep[0]);m.set("deepBest",deep[best]);m.set("deepChosenSearch",value[picks[0]]);m.set("deepBestSearch",value[picks[best]]);
                            bool replace=best!=0&&blend(best)>blend(0)+deep_gap&&deep[best]>deep[0]+.5*deep_gap;   // the deep values must prefer it too
                            m.flag("deepFromScan",replace&&best>=picks.size()-scanned_moves);
                            if(replace&&weighted&&now()<deadline-.1){
                                // Never into a move that loses the king at once more often over the whole belief.
                                size_t scanned=0;
                                Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);
                                if(scanned&&whole.size()==actions.size()&&whole[picks[best]]>whole[picks[0]]+.02)replace=false;
                            }
                            m.flag("deepOverride",replace);
                            if(replace){m.text("deepSearchedMove",choice);choice=uci(actions[picks[best]]);}
                        }
                    }catch(const std::exception&){m.flag("deepCheckFailed",true);}   // the chosen move stands
                }
                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){
"""),
]


# Deep-check veto from the search's own boards (see the notes at the top).
EDITS['native/search.hpp'] += [
    ('    Vec root_king_sample;   // per root move: share of the search\'s own board weight on which it leaves our king capturable\n',
     '    Vec root_king_sample;   // per root move: share of the search\'s own board weight on which it leaves our king capturable\n'
     '    std::vector<Vec> root_board_values;Vec root_board_weights;   // per root move, the value the tree holds on each search board; the boards\' prior weights\n'),
    ('        root_king_sample.assign(actual->actions.size(),0.);\n',
     r"""        root_board_values.assign(actual->actions.size(),Vec());root_board_weights.clear();
        {
            double total=0.;
            for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){
                const auto& node=g.roots[i].node;
                if(node->histories[me]!=history||node->children.size()!=actual->actions.size()||i>=g.chance.size())continue;
                const double w=g.prior*g.chance[i];
                root_board_weights.push_back(w);total+=w;
                for(size_t a=0;a<actual->actions.size();a++)root_board_values[a].push_back(node->children[a]->value);
            }
            if(total>0.)for(auto& w:root_board_weights)w/=total;
        }
        root_king_sample.assign(actual->actions.size(),0.);
"""),
]
EDITS['native/brain.cpp'] += [
    ('        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));\n',
     '        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));\n'
     '        const double deep_broad=setting("FOW_DEEP_BROAD",.01),deep_tail=setting("FOW_DEEP_TAIL",1.),deep_tail_drop=setting("FOW_DEEP_TAIL_DROP",.25);\n'),
    ('                            m.flag("deepOverride",replace);\n',
     r"""                            {
                                // Veto: over all of the search's boards the replacement must not be worse than the move it replaces.
                                const auto& table=bot->search->root_board_values;const Vec& share=bot->search->root_board_weights;
                                if(best!=0&&table.size()==actions.size()&&!share.empty()
                                   &&table[picks[best]].size()==share.size()&&table[picks[0]].size()==share.size()){
                                    double broad=0.,tail=0.;
                                    for(size_t i=0;i<share.size();i++){
                                        const double d=table[picks[best]][i]-table[picks[0]][i];
                                        broad+=share[i]*d;
                                        if(d<=-deep_tail_drop)tail+=share[i];
                                    }
                                    m.set("deepBroad",broad);m.set("deepTail",tail);m.set("deepBroadBoards",share.size());
                                    const bool veto=replace&&((deep_broad>=0.&&broad<-deep_broad)||tail>deep_tail);
                                    m.flag("deepVeto",veto);
                                    if(veto)replace=false;
                                }
                            }
                            m.flag("deepOverride",replace);
"""),
]


# Unpredictability among the moves the search mixes over (see the notes at the top).
EDITS['native/brain.cpp'] += [
    ('        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));\n',
     '        const int deep_scan_depth=int(setting("FOW_DEEP_SCAN_DEPTH",4.));\n'
     '        const double unpredict_floor=setting("FOW_UNPREDICT",0.),unpredict_slack=setting("FOW_UNPREDICT_SLACK",.02),unpredict_ratio=setting("FOW_UNPREDICT_RATIO",.7);\n'
     '        const size_t unpredict_boards=size_t(setting("FOW_UNPREDICT_BOARDS",8.));\n'
     '        const size_t stealth_moves=size_t(setting("FOW_STEALTH_MOVES",0.));const double stealth_slack=setting("FOW_STEALTH_SLACK",.04);\n'
     '        const bool stealth_setup=setting("FOW_STEALTH_SETUP",0.)>0.,stealth_fresh=setting("FOW_STEALTH_FRESH",0.)>0.;\n'),
    ('                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){\n',
     r"""                if((unpredict_floor>0.||(stealth_moves>0&&seq<=stealth_moves)) && !empty && !prefix && choice!="-" && move_table.ready() && bot->search->root_actions.size()>1
                   && bot->search->root_mean.size()==bot->search->root_actions.size() && bot->search->root_values.size()==bot->search->root_actions.size()
                   && !bot->belief.states.empty() && now()<deadline-.3){
                    // Unpredictability. Among the moves the search itself mixes over, play the one an opponent's move model
                    // finds least likely on the boards we think most likely, so that its picture of our position degrades.
                    try{
                        const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;const Vec& mean=bot->search->root_mean;
                        size_t chosen=actions.size();
                        for(size_t a=0;a<actions.size();a++)if(uci(actions[a])==choice)chosen=a;
                        double top=0.;
                        for(double x:mean)top=std::max(top,x);
                        std::vector<size_t> open;
                        // Stealth opening: on our first moves every move valued within the slack is open, whatever its share.
                        const bool stealth=stealth_moves>0&&seq<=stealth_moves;
                        // Setup (FOW_STEALTH_SETUP=1): only the moves of a fixed hidden set-up are open on stealth turns: both
                        // fianchettoes, e3 and d3, the knights behind them, a3, h3 and short castling (mirrored for Black).
                        const bool setup=stealth&&stealth_setup;
                        auto scripted=[&](Move x){
                            static const int plan[11][3]={{9,17,0},{14,22,0},{2,9,2},{5,14,2},{12,20,0},{11,19,0},{6,12,1},{1,11,1},{8,16,0},{15,23,0},{4,6,5}};
                            const State& s=bot->belief.states.front();
                            for(auto& step:plan){
                                const int from=side?step[0]:step[0]^56,to=side?step[1]:step[1]^56;
                                if(x.from==from&&x.to==to&&x.promotion<0&&s.kind(from)==step[2]&&(s.colors[side]&bit(from)))return true;
                            }
                            return false;
                        };
                        // Fresh (FOW_STEALTH_FRESH=1): on stealth turns only a man still on its starting square may move, and the king
                        // only to castle, so that every man develops once and nothing shuffles.
                        auto fresh=[&](Move x){
                            if(!stealth_fresh)return true;
                            const State& s=bot->belief.states.front();
                            const int from=side?x.from:x.from^56,to=side?x.to:x.to^56;
                            switch(s.kind(x.from)){
                                case 0:return from/8==1;
                                case 1:return from==1||from==6;
                                case 2:return from==2||from==5;
                                case 3:return from==0||from==7;
                                case 4:return from==3;
                                case 5:return from==4&&(to==6||to==2);
                            }
                            return false;
                        };
                        if(chosen<actions.size())for(size_t a=0;a<actions.size();a++)
                            if(a==chosen||(setup?(scripted(actions[a])&&value[a]>=value[chosen]-stealth_slack)
                                 :stealth?(fresh(actions[a])&&value[a]>=value[chosen]-stealth_slack)
                                         :(unpredict_floor>0.&&mean[a]>=unpredict_floor*top&&value[a]>=value[chosen]-unpredict_slack)))open.push_back(a);
                        m.set("unpredictOpen",open.size());m.flag("stealthTurn",stealth);
                        if(open.size()>1){
                            const auto& states=bot->belief.states;const auto& weights=bot->belief.weights;
                            const bool weighted=weights.size()==states.size();
                            const size_t take=std::min(states.size(),std::max<size_t>(1,unpredict_boards));
                            std::vector<size_t> boards(states.size());
                            for(size_t i=0;i<boards.size();i++)boards[i]=i;
                            if(weighted&&take<boards.size())
                                std::partial_sort(boards.begin(),boards.begin()+take,boards.end(),[&](size_t a,size_t b){return weights[a]>weights[b];});
                            boards.resize(take);
                            Vec likely(actions.size(),0.),shown(actions.size(),0.);double mass=0.;
                            const double mine=side?1.:-1.;
                            for(size_t b:boards){
                                const State& s=states[b];
                                Move list[256];int count=0;
                                moves(s,s.turn,[&](Move x){if(count<256)list[count++]=x;});
                                if(count<2)continue;
                                std::vector<Move> all(list,list+count);std::vector<State> kids;kids.reserve(size_t(count));
                                for(int i=0;i<count;i++)kids.push_back(apply(s,list[i]));
                                Vec engine;bool have=false;
                                U theirs=s.pieces[5]&s.colors[!side];
                                if(theirs&&!attacked(s,__builtin_ctzll(theirs),side)){
                                    try{engine=bot->evaluators[0]->children(s,all,kids,now()+.2);have=engine.size()==size_t(count);}catch(...){have=false;}
                                }
                                policy::Context context(s,-1);
                                float z[256],best=-2.f,peak=-1e30f,total=0.f;
                                if(have)for(int i=0;i<count;i++)best=std::max(best,float(mine*engine[size_t(i)]));
                                for(int i=0;i<count;i++){
                                    int f[policy::SLOTS];policy::features(s,context,list[i],f);
                                    z[i]=move_table.score(f);
                                    if(have){
                                        const float v=float(mine*engine[size_t(i)]);
                                        z[i]+=engine_terms[0]*v+engine_terms[1]*std::min(best-v,.3f)
                                             +engine_terms[2]*(v>=best-1e-6f?1.f:0.f)+engine_terms[3]*(v>=best-.03f?1.f:0.f);
                                    }
                                    peak=std::max(peak,z[i]);
                                }
                                for(int i=0;i<count;i++){z[i]=std::exp(z[i]-peak);total+=z[i];}
                                for(int i=0;i<count;i++)z[i]/=total;
                                if(move_book.ready())if(const auto* entry=move_book.find(s))move_book.blend(*entry,list,count,z);
                                const double w=weighted?double(weights[b]):1.;
                                for(size_t a:open)for(int i=0;i<count;i++)
                                    if(list[i].from==actions[a].from&&list[i].to==actions[a].to&&list[i].promotion==actions[a].promotion){
                                        likely[a]+=w*double(z[i]);
                                        // would the opponent see the move: a capture, or a man on a square it looks at afterwards
                                        const bool capture=(s.colors[!side]&bit(list[i].to))!=0;
                                        if(capture||(::visible(kids[size_t(i)],!side)&bit(list[i].to)))shown[a]+=w;
                                        break;
                                    }
                                mass+=w;
                            }
                            if(mass>0.){
                                size_t pick=chosen;
                                if(setup){
                                    // The least likely of the set-up's moves that are open now (the chosen move stands only if it is one of them).
                                    bool have=scripted(actions[chosen]);
                                    for(size_t a:open){
                                        if(a==chosen)continue;
                                        if(!have||likely[a]<likely[pick]){pick=a;have=true;}
                                    }
                                }else if(stealth){
                                    // Prefer a move the opponent would not see on (nearly) any of these boards, then the least likely one.
                                    auto hidden=[&](size_t a){return shown[a]<=.05*mass;};
                                    for(size_t a:open){
                                        if(hidden(a)!=hidden(pick)){if(hidden(a))pick=a;continue;}
                                        if(likely[a]<likely[pick])pick=a;
                                    }
                                    m.set("stealthShown",shown[pick]/mass);
                                }else for(size_t a:open)if(likely[a]<likely[pick])pick=a;
                                m.set("unpredictChosen",likely[chosen]/mass);m.set("unpredictPick",likely[pick]/mass);
                                bool swap=pick!=chosen&&(setup||likely[pick]<unpredict_ratio*likely[chosen]||(stealth&&shown[pick]<=.05*mass&&shown[chosen]>.05*mass));
                                if(swap&&weighted&&now()<deadline-.1){
                                    size_t scanned=0;
                                    Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);
                                    if(scanned&&whole.size()==actions.size()&&whole[pick]>whole[chosen]+.005)swap=false;
                                }
                                m.flag("unpredictSwitch",swap);
                                if(swap){m.text("unpredictSearchedMove",choice);choice=uci(actions[pick]);}
                            }
                        }
                    }catch(const std::exception&){m.flag("unpredictFailed",true);}   // the chosen move stands
                }
                if(layer.enabled && !empty && !prefix && choice!="-" && !bot->search->root_actions.empty()){
"""),
]

# fast54: the king check can read the chance of losing the king as the larger of the weight share and the plain share of boards.
EDITS['native/search.hpp'] += [
    ('    // The same share over every compatible board, by belief weight. Stops at the deadline with what it has.\n',
     r'''    // As king_loss_shares, and in the same pass the plain share of boards (each counting the same) into `counts`.
    Vec king_loss_both(const Pool& belief,double deadline,size_t& scanned,Vec& counts) const {
        Vec loss(root_actions.size());counts.assign(root_actions.size(),0.);double total=0.;scanned=0;
        const bool weighted=belief.weights.size()==belief.states.size();
        for(size_t i=0;i<belief.states.size();i++){
            if((i&1023)==0&&now()>=deadline)break;
            const double w=weighted?belief.weights[i]:1.;
            if(w<=0.)continue;
            const State& s=belief.states[i];
            policy::KingWatch watch(s,me);total+=w;scanned++;
            for(size_t a=0;a<root_actions.size();a++)if(policy::king_falls(s,watch,root_actions[a],me)){loss[a]+=w;counts[a]+=1.;}
        }
        if(total>0.)for(auto& x:loss)x/=total;
        if(scanned)for(auto& x:counts)x/=double(scanned);
        return loss;
    }
    // The same share over every compatible board, by belief weight. Stops at the deadline with what it has.
'''),
]
EDITS['native/brain.cpp'] += [
    ('        const double king_aversion=setting("FOW_KING_AVERSION",0.);const bool king_pessimist=setting("FOW_KING_PESSIMIST",0.)>0.;\n',
     '        const double king_aversion=setting("FOW_KING_AVERSION",0.);const bool king_pessimist=setting("FOW_KING_PESSIMIST",0.)>0.;\n'
     '        // FOW_KING_COUNT=c: the chance is the larger of the weight share and c times the plain share of compatible boards.\n'
     '        const double king_count=setting("FOW_KING_COUNT",0.);\n'),
    ('                    Vec whole=bot->search->king_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+.2)),scanned);\n'
     '                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};\n',
     '                    Vec counts;const double scan_until=std::max(now()+.01,std::min(deadline-.05,now()+.2));\n'
     '                    Vec whole=king_count>0.?bot->search->king_loss_both(bot->belief,scan_until,scanned,counts):bot->search->king_loss_shares(bot->belief,scan_until,scanned);\n'
     '                    const Vec weight_share=whole;\n'
     '                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,king_count*counts[a]));\n'
     '                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};\n'),
    ('                        m.set("kingRiskWhole",whole[searched]);m.set("kingRiskSample",sample[searched]);m.set("kingRiskLeast",least);\n',
     '                        m.set("kingRiskWhole",whole[searched]);m.set("kingRiskSample",sample[searched]);m.set("kingRiskLeast",least);\n'
     '                        if(counts.size()==whole.size()){m.set("kingRiskCount",counts[searched]);m.set("kingRiskWeight",weight_share[searched]);}\n'),
]


# fast55: the king check can charge a move only for the chance of losing the king that the move itself adds.
EDITS['native/brain.cpp'] += [
    ('        const double king_count=setting("FOW_KING_COUNT",0.);\n',
     '        const double king_count=setting("FOW_KING_COUNT",0.);\n'
     '        // FOW_KING_SELF=s: extra cost s per unit of the chance a move adds over leaving the king where it is.\n'
     '        const double king_self=setting("FOW_KING_SELF",0.);\n'),
    ('                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,king_count*counts[a]));\n'
     '                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};\n',
     '                    if(counts.size()==whole.size())for(size_t a=0;a<whole.size();a++)whole[a]=std::max(whole[a],std::min(1.,king_count*counts[a]));\n'
     '                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};\n'
     '                    // The chance of losing the king when it stays put and no line is opened: the median over the moves of other men.\n'
     '                    double king_base=0.;\n'
     '                    if(king_self>0.&&!bot->belief.states.empty()){\n'
     '                        const int own_king=policy::KingWatch(bot->belief.states[0],bot->search->me).king;\n'
     '                        Vec quiet;for(size_t a=0;a<actions.size();a++)if(actions[a].from!=own_king)quiet.push_back(whole[a]);\n'
     '                        if(!quiet.empty()){std::nth_element(quiet.begin(),quiet.begin()+quiet.size()/2,quiet.end());king_base=quiet[quiet.size()/2];}\n'
     '                    }\n'
     '                    auto excess=[&](size_t a){return std::max(0.,whole[a]-king_base);};\n'),
    ('                        return -risk(a)+(1.-risk(a))*rest-king_aversion*risk(a);\n',
     '                        return -risk(a)+(1.-risk(a))*rest-king_aversion*risk(a)-king_self*excess(a);\n'),
    ('                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+king_gap\n'
     '                            &&(plain_rule?understated:(risk(searched)>=king_gap&&risk(best)<risk(searched)));\n',
     '                        const bool self_rule=king_self>0.&&excess(searched)>=king_gap&&whole[best]<whole[searched];\n'
     '                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+king_gap\n'
     '                            &&(plain_rule?(understated||self_rule):(risk(searched)>=king_gap&&risk(best)<risk(searched)));\n'),
    ('                        if(counts.size()==whole.size()){m.set("kingRiskCount",counts[searched]);m.set("kingRiskWeight",weight_share[searched]);}\n',
     '                        if(counts.size()==whole.size()){m.set("kingRiskCount",counts[searched]);m.set("kingRiskWeight",weight_share[searched]);}\n'
     '                        if(king_self>0.){m.set("kingBase",king_base);m.set("kingExcess",excess(searched));m.flag("kingSelfRule",self_rule&&replace);}\n'),
]


# fast56: the opponent's choice among its root information sets can be priced in nats instead of free.
EDITS['native/search.hpp'] += [
    ('    double alt=0.,prior=0.,reach=0.,value=0.;',
     '    double alt=0.,prior=0.,reach=0.,value=0.,value_sum=0.,weight_sum=0.;'),
    ('    double leaf_silent=0.;',
     '    double leaf_silent=0.;double gadget_kl=0.;'),
    ('leaf_silent=o.leaf_silent;',
     'leaf_silent=o.leaf_silent;gadget_kl=o.gadget_kl;'),
    ('        pmax=0.;for(auto& g:groups)pmax=std::max(pmax,g.enter.strategy[0]);\n',
     r'''        if(gadget_kl>0.){
            // Priced choice: reach = prior * exp(-(our averaged value in the set - the lowest) / gadget_kl), normalised.
            double low=1e9,total=0.;
            auto mean=[](const Group& g){return g.weight_sum>0.?g.value_sum/g.weight_sum:0.;};
            for(auto& g:groups)low=std::min(low,mean(g));
            for(auto& g:groups){g.reach=g.prior*std::exp(-(mean(g)-low)/gadget_kl);total+=g.reach;}
            if(total>0.)for(auto& g:groups)g.reach/=total;
            pmax=1.;
            return;
        }
        pmax=0.;for(auto& g:groups)pmax=std::max(pmax,g.enter.strategy[0]);
'''),
    ('            auto& g=groups[i];g.value=enters[i];g.enter.observe({-enters[i],-g.alt});\n',
     '            auto& g=groups[i];g.value=enters[i];g.enter.observe({-enters[i],-g.alt});\n'
     '            {const double w=double(iterations+1);g.value_sum+=w*enters[i];g.weight_sum+=w;}\n'),
]
EDITS['native/brain.cpp'] += [
    ('        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n',
     '        const double leaf_silent=setting("FOW_LEAF_SILENT",0.);\n'
     '        // FOW_GADGET_KL=l: the opponent may shift weight between its root information sets at l per nat (0: Obscuro\'s free choice).\n'
     '        const double gadget_kl=setting("FOW_GADGET_KL",0.);\n'),
    ('bot->search->leaf_silent=leaf_silent;',
     'bot->search->leaf_silent=leaf_silent;bot->search->gadget_kl=gadget_kl;'),
]


# fast58: each board of the belief remembers the opponent's last four moves on its heaviest way in, and the move
# model adds a weight for how a move relates to them (FOW_HISTORY_FILE names the 361 weights; the feature is
# policy::history_entry in move_policy/policy.hpp). Offline, on held-out arena games, these weights add 0.086 nats
# a move to the table among the moves we cannot tell apart, and 0.22 from the mover's move 41 on
# (move_policy/hist_probe.py). Without the file nothing changes.
FAST58_BELIEF = [
    ('    const policy::Book* book=nullptr;   // opening book blended into the table for the first moves\n',
     '    const policy::Book* book=nullptr;   // opening book blended into the table for the first moves\n'
     '#define FOW_HISTORY_BELIEF 1\n'
     '    // History (see prepare.py): per board, the opponent\'s last four moves on its heaviest way in; with weights\n'
     '    // loaded, the model adds one for how each move relates to them.\n'
     '    std::vector<uint64_t> memory;const policy::History* history=nullptr;\n'),
    ('        std::unordered_map<State,float,Hash> next;next.reserve(std::min(pool.capacity,n*2)+16);\n',
     '        // History: a board reached in several ways keeps the remembered moves of its heaviest way in.\n'
     '        struct Carry{float w=0.f,top=0.f;uint64_t memory=0;operator float() const{return w;}};\n'
     '        const bool recall=pool.history&&pool.history->ready();const bool recalled=recall&&have&&pool.memory.size()==n;\n'
     '        std::unordered_map<State,Carry,Hash> next;next.reserve(std::min(pool.capacity,n*2)+16);\n'),
    ('        auto insert=[&](const State& child,float w){\n            next[child]+=w;\n',
     '        auto insert=[&](const State& child,float w,uint64_t memory){\n'
     '            auto& c=next[child];c.w+=w;if(w>c.top){c.top=w;c.memory=memory;}\n'),
    ('            using Weighted=std::pair<State,float>;\n',
     '            struct Weighted{State first;float second;uint64_t memory;Weighted(const State& s,float w,uint64_t m):first(s),second(w),memory(m){}};\n'),
    ('                policy::Context context(s,pool.last_to);\n                float z[256],top=-1e30f,total=0.f;\n',
     '                policy::Context context(s,pool.last_to);\n'
     '                const uint64_t past=recalled?pool.memory[size_t(&s-pool.states.data())]:0;\n'
     '                float z[256],top=-1e30f,total=0.f;\n'),
    ('                    z[i]=pool.table->score(f);\n',
     '                    z[i]=pool.table->score(f);\n'
     '                    if(recall)z[i]+=pool.history->weight[policy::history_entry(s,list[i],past)];\n'),
    ('                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor);\n',
     '                for(auto& e:fit)out.emplace_back(e.second,z[e.first]*scale+floor,recall?policy::remember(past,list[e.first]):0);\n'),
    ('                    for(auto& e:out)insert(e.first,e.second);\n',
     '                    for(auto& e:out)insert(e.first,e.second,e.memory);\n'),
    ('                        for(auto& e:batch)insert(e.first,e.second);\n',
     '                        for(auto& e:batch)insert(e.first,e.second,e.memory);\n'),
    ('            insert(s,have?pool.weights[i]:even);\n',
     '            insert(s,have?pool.weights[i]:even,recalled?pool.memory[i]:0);\n'),
    ('        for(auto& e:next){boards.push_back(e.first);weights.push_back(float(e.second/total));}\n',
     '        for(auto& e:next){boards.push_back(e.first);weights.push_back(float(e.second/total));}\n'
     '        std::vector<uint64_t> memory;if(recall){memory.reserve(next.size());for(auto& e:next)memory.push_back(e.second.memory);}\n'),
    ('        pool.states.swap(boards);pool.weights.swap(weights);pool.started=true;pool.pending=false;pool.error.clear();\n        pool.weighted_updates++;',
     '        pool.states.swap(boards);pool.weights.swap(weights);pool.memory.swap(memory);pool.started=true;pool.pending=false;pool.error.clear();\n        pool.weighted_updates++;'),
    # Our own move: boards it makes identical add their weights; the heavier one's memory stays.
    ('            std::unordered_map<State,float,Hash> merged;merged.reserve(pool.states.size());\n',
     '            std::unordered_map<State,float,Hash> merged;merged.reserve(pool.states.size());\n'
     '            const bool recalled=pool.memory.size()==pool.states.size();\n'
     '            std::unordered_map<State,std::pair<float,uint64_t>,Hash> heaviest;if(recalled)heaviest.reserve(pool.states.size());\n'),
    ('                merged[apply(s,m)]+=pool.weights[i];\n',
     '                const State child=apply(s,m);merged[child]+=pool.weights[i];\n'
     '                if(recalled){auto& b=heaviest[child];if(pool.weights[i]>b.first)b={pool.weights[i],pool.memory[i]};}\n'),
    ('            for(auto& e:merged){boards.push_back(e.first);weights.push_back(e.second);}\n'
     '            pool.states.swap(boards);pool.weights.swap(weights);pool.pending=true;return 0;\n',
     '            for(auto& e:merged){boards.push_back(e.first);weights.push_back(e.second);}\n'
     '            std::vector<uint64_t> memory;if(recalled){memory.reserve(merged.size());for(auto& e:merged)memory.push_back(heaviest[e.first].second);}\n'
     '            pool.states.swap(boards);pool.weights.swap(weights);pool.memory.swap(memory);pool.pending=true;return 0;\n'),
]
FAST58_BRAIN = [
    ('            move_book.cap=float(setting("FOW_BOOK_CAP",.8));\n        }\n',
     '            move_book.cap=float(setting("FOW_BOOK_CAP",.8));\n        }\n'
     '        // FOW_HISTORY_FILE: weights for how a move relates to the mover\'s last four moves (see policy.hpp).\n'
     '        static policy::History move_history;\n'
     '        if(const char* text=std::getenv("FOW_HISTORY_FILE")){\n'
     '            std::string path=packaged(text);\n'
     '            if(!path.empty()&&!move_history.load(path))std::cerr<<"brain: move history weights not loaded from "<<path<<"; playing without them"<<std::endl;\n'
     '        }\n'),
    ('if(move_book.ready())bot->belief.book=&move_book;}',
     'if(move_book.ready())bot->belief.book=&move_book;if(move_history.ready())bot->belief.history=&move_history;}'),
]
EDITS['native/belief.cpp'] += FAST58_BELIEF
EDITS['native/brain.cpp'] += FAST58_BRAIN


# fast59: two settings, both off by default.
# FOW_HISTORY_SHARE=s: a board reached in several ways keeps its remembered moves only if the heaviest way in holds
# at least s of its weight; otherwise it forgets them. (With fast58 alone the true board remembered a move other
# than the one really played on about a fifth of its turns, and its standing in the belief did not improve.)
# FOW_KEEP_RATE=r: the boards kept after a weighted update fall with the clock, r per second left and never below
# 5,000. In one control game of runs/v12-priced-choice-v11 a belief that stayed at 100,000 boards cost about 3 s a
# move and the clock ended at 3.6 s; the search limit already falls with the clock, the belief did not.
FAST59_BELIEF = [
    ('    std::vector<uint64_t> memory;const policy::History* history=nullptr;\n',
     '    std::vector<uint64_t> memory;const policy::History* history=nullptr;\n'
     '#define FOW_HISTORY_SHARE 1\n'
     '    float history_share=0.f;   // a merged board keeps the memory only if its heaviest way in holds this share of its weight\n'),
    ('for(auto& e:next)memory.push_back(e.second.memory);',
     'for(auto& e:next)memory.push_back(e.second.top>=pool.history_share*e.second.w?e.second.memory:0);'),
    ('for(auto& e:merged)memory.push_back(heaviest[e.first].second);',
     'for(auto& e:merged){const auto& b=heaviest[e.first];memory.push_back(b.first>=pool.history_share*e.second?b.second:0);}'),
]
FAST59_BRAIN = [
    ('if(move_history.ready())bot->belief.history=&move_history;}',
     'if(move_history.ready()){bot->belief.history=&move_history;bot->belief.history_share=float(setting("FOW_HISTORY_SHARE",0.));}}'),
    ('        const size_t belief_keep=size_t(setting("FOW_BELIEF_KEEP",0.)),',
     '        const double keep_rate=setting("FOW_KEEP_RATE",0.);\n'
     '        const size_t belief_keep=size_t(setting("FOW_BELIEF_KEEP",0.)),'),
    ('if(belief_rate>0.)bot->belief.capacity=std::max(opt.overflow_sample,',
     'if(keep_rate>0.&&belief_keep)bot->belief.keep=std::min(belief_keep,std::max<size_t>(5000,size_t(keep_rate*std::max(1.,bank-(now()-started)))));\n'
     '                        if(belief_rate>0.)bot->belief.capacity=std::max(opt.overflow_sample,'),
    ('m.set("beliefSeconds",elapsed);',
     'm.set("beliefSeconds",elapsed);m.set("beliefKeep",bot->belief.keep);'),
]
EDITS['native/belief.cpp'] += FAST59_BELIEF
EDITS['native/brain.cpp'] += FAST59_BRAIN


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    work = Path(sys.argv[1]).resolve()
    stock, target = work / 'v7-stock', work / (sys.argv[2] if len(sys.argv) > 2 else 'v7-fast')
    if target.exists():
        raise SystemExit(f'{target} already exists; refusing to overwrite')
    subprocess.run(['sha256sum', '--check', '--quiet', 'SHA256SUMS'], cwd=stock, check=True)
    shutil.copytree(stock, target)
    shutil.copy(HERE / 'decision_layer.hpp', target / 'native/decision_layer.hpp')
    policy = HERE / 'policy.hpp' if (HERE / 'policy.hpp').exists() else HERE.parent / 'move_policy/policy.hpp'
    shutil.copy(policy, target / 'native/policy.hpp')
    engine =work / (sys.argv[3] if len(sys.argv) > 3 else 'sf-fast') / 'src/stockfish'
    shutil.copy(engine, target / 'bin/stockfish14')
    for name, edits in EDITS.items():
        source = target / name
        text = source.read_text()
        for old, new in edits:
            if text.count(old) != 1:
                raise SystemExit(f'{name} does not contain exactly one: {old!r}')
            text = text.replace(old, new)
        if name == 'native/search.hpp':
            plain, turn = 'std::lock_guard<std::mutex> guard(mutex);', 'Turn guard(*this);'
            solver = turn + '\n                    if(worker_error)std::rethrow_exception(worker_error);'
            if text.count(plain) != 8:
                raise SystemExit(f'expected 8 tree-lock sites in search.hpp, found {text.count(plain)}')
            text = text.replace(plain, turn)
            if text.count(solver) != 1:
                raise SystemExit('solver lock site not found')
            text = text.replace(solver, solver.replace(turn, plain))
        source.write_text(text)
    subprocess.run(['c++', '-O3', '-std=c++17', '-pthread', 'native/brain.cpp', '-o', 'bin/brain'],
                   cwd=target, check=True)
    record = dict(package=target.name, engine=sha(target / 'bin/stockfish14'), stockBrain=sha(stock / 'bin/brain'), brain=sha(target / 'bin/brain'),
                  sources={name: sha(target / name) for name in EDITS}, header=sha(target / 'native/decision_layer.hpp'))
    (work / f'{target.name}.prepared.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
