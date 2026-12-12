"""Install the private, root-local tactical expansion experiment on stock RC12c."""
from pathlib import Path
import sys


def replace(source, needle, replacement, count=1):
    if source.count(needle) != count:
        raise ValueError(f"Unexpected parent source near {needle!r}")
    return source.replace(needle, replacement)


FRONTIER = """
    // These queues only schedule ordinary full-menu expansion. They never supply
    // action utilities, counterfactual reach, regret updates, or move overrides.
    struct QuietLanding { int square; U hidden_attackers; };
    bool quiet_frontier=false;
    size_t quiet_probes=0,quiet_replies=0,quiet_responses=0,quiet_published=0;
    std::unordered_map<const Node*,QuietLanding> quiet_requested;
    std::deque<NodePtr> quiet_followup;

    static U quiet_attackers(const State& before,const Move& move,const State& after) {
        const int kind=before.kind(move.from);
        if(kind<1 || kind>4 || before.occupied()&bit(move.to))return 0;
        const int target=move.to;
        const U enemy=before.colors[!before.turn];
        const U occupied=after.occupied();
        const U attacks=(pawns[before.turn][target]&after.pieces[0]) |
            (knights[target]&after.pieces[1]) | (kings[target]&after.pieces[5]) |
            (slides(target,occupied,true,false)&(after.pieces[2]|after.pieces[4])) |
            (slides(target,occupied,false,true)&(after.pieces[3]|after.pieces[4]));
        return attacks & enemy & ~::visible(before,before.turn);
    }

    NodePtr quiet_capture_leaf(const NodePtr& opponent, QuietLanding landing) const {
        NodePtr best;
        for(size_t i=0;i<opponent->children.size();++i) {
            const auto& reply=opponent->info->actions[i];
            if(reply.to!=landing.square || !(landing.hidden_attackers & bit(reply.from)))continue;
            const auto& child=opponent->children[i];
            if(child->terminal || child->expanding || !child->children.empty() ||
               quiet_requested.count(child.get()))continue;
            if(!best || child->value<best->value)best=child;
        }
        return best;
    }

    NodePtr request_response(const NodePtr& child) {
        quiet_requested.emplace(child.get(),QuietLanding{-1,0});
        ++quiet_responses;
        return child;
    }

    // Called under the ordinary worker tree lock, after sampling a strategy root.
    NodePtr quiet_target(const NodePtr& root,uint64_t attempt) {
        if(!quiet_frontier || attempt%8 || quiet_replies+quiet_responses>=64 || quiet_probes>=256)return {};
        ++quiet_probes;
        while(!quiet_followup.empty()) {
            auto child=quiet_followup.front();
            quiet_followup.pop_front();
            if(!child->expanding && child->children.empty() && !quiet_requested.count(child.get()))
                return request_response(child);
        }
        if(!actual || root->info!=actual || root->fresh || root->children.empty())return {};
        auto& policy=actual->rm.strategy;
        const size_t none=policy.size();
        std::array<size_t,2> ranked{none,none};
        for(size_t i=0;i<policy.size();++i) {
            if(policy[i]<=0)continue;
            if(ranked[0]==none || policy[i]>policy[ranked[0]]) {
                ranked[1]=ranked[0];
                ranked[0]=i;
            } else if(ranked[1]==none || policy[i]>policy[ranked[1]])ranked[1]=i;
        }
        for(size_t i:ranked) {
            if(i==none)break;
            auto& child=root->children[i];
            if(child->terminal || child->expanding || quiet_requested.count(child.get()))continue;
            const auto& move=actual->actions[i];
            QuietLanding landing{move.to,quiet_attackers(root->board,move,child->board)};
            if(!landing.hidden_attackers)continue;
            if(child->children.empty()) {
                quiet_requested.emplace(child.get(),landing);
                ++quiet_replies;
                return child;
            }
            if(auto next=quiet_capture_leaf(child,landing))return request_response(next);
        }
        return {};
    }

    void quiet_after_publish(const NodePtr& node) {
        if(!quiet_frontier || quiet_requested.empty())return;
        auto request=quiet_requested.find(node.get());
        if(request==quiet_requested.end())return;
        auto landing=request->second;
        quiet_requested.erase(request);
        ++quiet_published;
        if(landing.square>=0) {
            if(auto child=quiet_capture_leaf(node,landing))quiet_followup.push_back(child);
        }
    }
"""


def install(package):
    package = Path(package)
    search = package / 'native/search.hpp'
    src = replace(search.read_text(), '#include "client.hpp"', '#include <deque>\n#include "client.hpp"')
    src = replace(src, '    void copy_settings(const Search& o){',
                  FRONTIER + '\n    void copy_settings(const Search& o){\n        quiet_frontier=o.quiet_frontier;')
    src = replace(src, 'node->children=std::move(children);node->expanding=false;expansions++;',
                  'node->children=std::move(children);node->expanding=false;expansions++;quiet_after_publish(node);', 2)
    src = replace(src, 'auto& g=groups[gi];node=g.roots[draw(g.chance,random)].node;',
                  'auto& g=groups[gi];node=g.roots[draw(g.chance,random)].node;\n'
                  '            if(quiet_frontier){if(auto target=quiet_target(node,attempt))node=target;}')
    src = replace(src, 'auto& g=groups[gi];NodePtr node=g.roots[draw(g.chance,random)].node;',
                  'auto& g=groups[gi];NodePtr node=g.roots[draw(g.chance,random)].node;\n'
                  '        if(quiet_frontier){if(auto target=quiet_target(node,step-1))return target;}')
    src = replace(src, 'hard_deadline=deadline;double start=now();',
                  'quiet_followup.clear();quiet_requested.clear();\n'
                  '        quiet_probes=quiet_replies=quiet_responses=quiet_published=0;\n'
                  '        hard_deadline=deadline;double start=now();')
    src = replace(src, '        m.set("frontierOpen",',
                  '        if(quiet_frontier){m.set("quietFrontierProbes",quiet_probes);'
                  'm.set("quietFrontierReplies",quiet_replies);m.set("quietFrontierResponses",quiet_responses);'
                  'm.set("quietFrontierPublished",quiet_published);}\n        m.set("frontierOpen",')
    search.write_text(src)
    brain = package / 'native/brain.cpp'
    src = replace(brain.read_text(), '        const double frontier_seconds=',
                  '        const bool quiet_frontier=setting("FOW_QUIET_FRONTIER",0.)>0.;\n'
                  '        const double frontier_seconds=')
    src = replace(src, 'bot->search->frontier_seconds=frontier_seconds;',
                  'bot->search->frontier_seconds=frontier_seconds;bot->search->quiet_frontier=quiet_frontier;')
    brain.write_text(src)
    launch = package / 'launch.py'
    src = replace(launch.read_text(), 'fogitos-v11-rc12c', 'fogitos-v11-rc18')
    launch.write_text(replace(src, 'DEFAULTS = {', 'DEFAULTS = {\n    "FOW_QUIET_FRONTIER": "1",'))
    with (package / 'README.md').open('a') as output:
        output.write('\n## v11-RC18\nSearch can use a bounded share of its ordinary expansions on '
                     'quiet piece moves that expose the landing square to a hidden capture. '
                     'The opponent and the subsequent defender use their full legal menus.\n')


if __name__ == '__main__':
    install(sys.argv[1])
