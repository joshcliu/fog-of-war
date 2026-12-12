"""Worker fast82 (fast83: the same, and the first failed mirror of a search is reported): mirror boards. Inside the tree the opponent no longer knows where our unseen men stand.

  python mirror_install.py WORKER_DIR [--check]

Applied after deep_sample_install.py (fast81). Edits search.hpp and brain.cpp; changes nothing unless FOW_MIRROR
is set.

Why. Every board the search starts from has our own men where they really stand, so at its nodes the tree's
opponent knows all of them: it parries an attack from a man it cannot see, and it never takes a man that only a
hidden guard protects. Greek Gift's answer is the one part of their bot we never built ("mirror-partner
solving", -36 Elo when switched off): at the opponent's nodes up to four extra boards with our men placed
where the opponent may believe them; it cannot tell them from the real one, so it plays one reply for all.
Two stand-ins were tried here and lost: a flat credit for unseen king attacks (FOW_LEAF_SILENT) and an opponent
that ignores them (FOW_MODEL_ATTACK, -15.5 against v11). Both changed what the opponent does without changing
what it knows; this changes what it knows and lets its own regrets decide.

What.
  FOW_MIRROR=k        (0, the default: off) when an opponent's node is expanded, up to k mirror boards are made
                      from its board: one of our knights, bishops, rooks or queens that the opponent does not
                      see is moved one of its own moves to an empty square the opponent does not see either.
                      Per man the square that most changes what it attacks or guards (their men, and our men
                      they can take; their king counts nine times) is taken, and men for which nothing changes
                      make no mirror. A mirror is kept only if the opponent's view and its list of moves are
                      exactly those of the real board. Each of its replies is valued on the mirror by the engine
                      as on the real board (one more engine call a mirror).
  FOW_MIRROR_SHARE=x  (0.5) the mirrors' share of the weight when the opponent's regrets at that node are
                      updated; the real board has 1 - x. Our own values and the reported value never read a
                      mirror: they are positions that do not exist.
  FOW_MIRROR_DEPTH=d  (3) only at nodes at most d plies below the search's roots (1: its first reply; 3 also
                      the reply after next, which is the first reply of the next search's carried boards).
  FOW_MIRROR_MIN=s    (1) a man makes a mirror only if its move changes at least s of what it attacks or guards
                      (9: only when it changes an attack on their king).
Metrics when on: mirrorNodes (opponent nodes that got at least one), mirrorBoards, mirrorFailed, and from fast83
mirrorError (the first failure's text and board).

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

MEMBERS = r'''    // fast82 (fast_eval/mirror_install.py). Mirror boards: at an opponent's node up to mirror_count boards it cannot tell
    // from the node's own. One of our men it does not see stands one of its own moves away, on another square it
    // does not see. Each of its replies is valued on them, and its regrets weigh them beside the real board (cfr_pass).
    size_t mirror_count=0;double mirror_share=.5;int mirror_depth=3,mirror_min=1;
    std::atomic<uint64_t> mirror_nodes{0},mirror_made{0},mirror_failed{0};
    std::mutex mirror_lock;std::string mirror_error;   // fast83: the first failure of a search, for the metrics
    std::vector<std::vector<float>> mirror_values(const State& s,const std::vector<Move>& list,Evaluator& evaluator) {
        std::vector<std::vector<float>> result;
        if(s.turn==me||list.empty()||ply(s)-threat_root_ply>mirror_depth)return result;
        const bool opp=!me;const U seen=::visible(s,opp),occupied=s.occupied();
        const U marks=s.colors[opp]|(s.colors[me]&seen);   // their men, and our men they can take
        const U enemy_king=s.pieces[5]&s.colors[opp];
        struct Option {int score,from,to,kind;};std::vector<Option> options;
        auto reach=[&](int kind,int square,U occ){
            return kind==1?knights[square]:slides(square,occ,kind==2||kind==4,kind==3||kind==4);
        };
        U hidden=s.colors[me]&~seen&(s.pieces[1]|s.pieces[2]|s.pieces[3]|s.pieces[4]);
        while(hidden){
            const int from=pop(hidden),kind=s.kind(from);
            if(s.rights&bit(from))continue;   // a rook that still carries a castling right stays
            const U here=reach(kind,from,occupied)&marks;
            U steps=reach(kind,from,occupied)&~occupied&~seen;
            Option best{0,from,-1,kind};
            while(steps){
                const int to=pop(steps);
                const U changed=here^(reach(kind,to,(occupied&~bit(from))|bit(to))&marks);
                const int score=__builtin_popcountll(changed)+((changed&enemy_king)?8:0);
                if(score>best.score)best=Option{score,from,to,kind};
            }
            if(best.to>=0&&best.score>=mirror_min)options.push_back(best);
        }
        if(options.empty())return result;
        std::stable_sort(options.begin(),options.end(),[](const Option& a,const Option& b){return a.score>b.score;});
        const std::string view=observation(s,opp);
        for(auto& option:options){
            if(result.size()>=mirror_count)break;
            State mirror=s;const bool promoted=(s.promoted&bit(option.from))!=0;
            mirror.erase(option.from);mirror.put(option.to,option.kind,me,promoted);
            if(observation(mirror,opp)!=view)continue;
            auto replies=actions(mirror);
            if(replies.size()!=list.size())continue;
            bool same=true;
            for(size_t i=0;i<list.size()&&same;i++)
                same=replies[i].from==list[i].from&&replies[i].to==list[i].to&&replies[i].promotion==list[i].promotion;
            if(!same)continue;
            std::vector<State> boards;boards.reserve(list.size());
            for(auto move:list)boards.push_back(::apply(mirror,move));
            try{
                auto values=evaluator.children(mirror,list,boards,hard_deadline);
                std::vector<float> row(values.size());
                for(size_t i=0;i<values.size();i++)row[i]=float(values[i]*(me?1:-1));
                result.push_back(std::move(row));
            }catch(const Deadline&){throw;}
            catch(const std::exception& error){
                // A mirror the engine cannot value is dropped; the engine is started again if the failure stopped it.
                mirror_failed.fetch_add(1,std::memory_order_relaxed);
                {std::lock_guard<std::mutex> hold(mirror_lock);if(mirror_error.empty())mirror_error=std::string(error.what())+" @ "+to_fen(mirror);}
                evaluator.restart(hard_deadline);
            }
        }
        if(!result.empty()){
            mirror_nodes.fetch_add(1,std::memory_order_relaxed);mirror_made.fetch_add(result.size(),std::memory_order_relaxed);
        }
        return result;
    }
'''

SEARCH = [
    # the node keeps its mirrors' values
    ('    int arrived=-1;                // square the move into this node landed on\n',
     '    int arrived=-1;                // square the move into this node landed on\n'
     '    std::vector<std::vector<float>> mirrors;   // fast82: each reply\'s value on boards the opponent cannot tell from this one\n', 1),
    # the weight of a node's mirrors together, the real board being 1
    ('inline double tree_model_cut=0.;   // model moves with a smaller chance are stood for by one of them, drawn at each visit\n',
     'inline double tree_model_cut=0.;   // model moves with a smaller chance are stood for by one of them, drawn at each visit\n'
     'inline double tree_mirror_weight=0.;   // fast82: weight of a node\'s mirror boards together in the opponent\'s regrets, the real board being 1\n', 1),
    # the opponent's regrets weigh the mirrors; nothing else reads them
    ('            auto& entry=accum[it->second];entry.mass+=reach;\n'
     '            for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*reach*action_values[a];\n'
     '            return dot(p,action_values);\n',
     '            auto& entry=accum[it->second];entry.mass+=reach;\n'
     '            for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*reach*action_values[a];\n'
     '            if(update&&player!=me&&tree_mirror_weight>0.&&!node->mirrors.empty()){\n'
     '                // fast82: the opponent cannot tell these boards from the real one, so its regrets count them too.\n'
     '                const double w=reach*tree_mirror_weight/double(node->mirrors.size());\n'
     '                for(auto& row:node->mirrors)if(row.size()==p.size()){\n'
     '                    entry.mass+=w;\n'
     '                    for(size_t a=0;a<p.size();a++)entry.utility[a]+=sign*w*double(row[a]);\n'
     '                }\n'
     '            }\n'
     '            return dot(p,action_values);\n', 1),
    # members and the mirror maker
    ('    double leaf_blind=0.;   // fast77: charge for a reply that attacks our king unseen (see fast_eval/leaf_blind_install.py)\n',
     '    double leaf_blind=0.;   // fast77: charge for a reply that attacks our king unseen (see fast_eval/leaf_blind_install.py)\n'
     + MEMBERS, 1),
    ('leaf_silent=o.leaf_silent;gadget_kl=o.gadget_kl;leaf_blind=o.leaf_blind;',
     'leaf_silent=o.leaf_silent;gadget_kl=o.gadget_kl;leaf_blind=o.leaf_blind;'
     'mirror_count=o.mirror_count;mirror_share=o.mirror_share;mirror_depth=o.mirror_depth;mirror_min=o.mirror_min;', 1),
    # direct expansion
    ('            auto values=evaluator.children(node->board,list,boards,hard_deadline);\n',
     '            auto values=evaluator.children(node->board,list,boards,hard_deadline);\n'
     '            std::vector<std::vector<float>> mirrors;\n'
     '            if(mirror_count>0)mirrors=mirror_values(node->board,list,evaluator);\n', 1),
    ('            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;\n'
     '            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;\n',
     '            node->mirrors=std::move(mirrors);\n'
     '            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;\n'
     '            ns_publish.fetch_add(nanos(now()-t3),std::memory_order_relaxed);return true;\n', 1),
    # batched expansion
    ('        std::vector<std::array<std::string,3>> events;Vec values;bool valued=false;\n',
     '        std::vector<std::array<std::string,3>> events;Vec values;bool valued=false;\n'
     '        std::vector<std::vector<float>> mirrors;\n', 1),
    ('                item.values=evaluator.children(item.node->board,item.list,item.boards,hard_deadline);\n',
     '                item.values=evaluator.children(item.node->board,item.list,item.boards,hard_deadline);\n'
     '                if(mirror_count>0)item.mirrors=mirror_values(item.node->board,item.list,evaluator);\n', 1),
    ('            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;\n'
     '        }\n'
     '        batch=std::move(waiting_items);\n',
     '            node->mirrors=std::move(item.mirrors);\n'
     '            node->fresh=true;node->children=std::move(children);set_model(node);node->expanding=false;expansions++;\n'
     '        }\n'
     '        batch=std::move(waiting_items);\n', 1),
    # each search: the weight, the counters, the metrics
    ('        pass_total=pause_total=0.;step=0;stop=false;worker_error=nullptr;full=false;\n',
     '        pass_total=pause_total=0.;step=0;stop=false;worker_error=nullptr;full=false;\n'
     '        tree_mirror_weight=mirror_count>0?mirror_share/std::max(1e-6,1.-mirror_share):0.;mirror_nodes=0;mirror_made=0;mirror_failed=0;\n'
     '        {std::lock_guard<std::mutex> hold(mirror_lock);mirror_error.clear();}\n', 1),
    ('        m.set("offPathWorlds",outside_actual);m.set("freshWorlds",fresh_roots);m.set("infosets",infos.size());\n',
     '        m.set("offPathWorlds",outside_actual);m.set("freshWorlds",fresh_roots);m.set("infosets",infos.size());\n'
     '        if(mirror_count>0){m.set("mirrorNodes",mirror_nodes.load());m.set("mirrorBoards",mirror_made.load());m.set("mirrorFailed",mirror_failed.load());\n'
     '            std::lock_guard<std::mutex> hold(mirror_lock);if(!mirror_error.empty())m.text("mirrorError",mirror_error);}\n', 1),
]
BRAIN = [
    ('        const double leaf_blind=setting("FOW_LEAF_BLIND",0.);\n',
     '        const double leaf_blind=setting("FOW_LEAF_BLIND",0.);\n'
     '        // fast82 (fast_eval/mirror_install.py). FOW_MIRROR=k: at the opponent\'s nodes up to k boards it cannot tell from the\n'
     '        // node\'s own (one of our unseen men a move away); FOW_MIRROR_SHARE=x: their share of the weight in its regrets;\n'
     '        // FOW_MIRROR_DEPTH=d: at nodes at most d plies below the roots; FOW_MIRROR_MIN=s: only men whose move changes that much. 0 off.\n'
     '        const size_t mirror_count=size_t(setting("FOW_MIRROR",0.));const double mirror_share=setting("FOW_MIRROR_SHARE",.5);\n'
     '        const int mirror_depth=int(setting("FOW_MIRROR_DEPTH",3.)),mirror_min=int(setting("FOW_MIRROR_MIN",1.));\n', 1),
    ('bot->search->leaf_silent=leaf_silent;bot->search->leaf_blind=leaf_blind;',
     'bot->search->leaf_silent=leaf_silent;bot->search->leaf_blind=leaf_blind;'
     'bot->search->mirror_count=mirror_count;bot->search->mirror_share=mirror_share;bot->search->mirror_depth=mirror_depth;bot->search->mirror_min=mirror_min;', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    out = {}
    bad = 0
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        out[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in out.items():
        (native / name).write_text(text)
    print('fast82 edits written')


if __name__ == '__main__':
    main()
