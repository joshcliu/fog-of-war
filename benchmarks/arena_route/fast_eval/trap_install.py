"""Worker fast67: caution about the king in the opening, and a check for positions with two unseen checks.

  python trap_install.py WORKER_DIR [--check]

Applied after attack_ramp_install.py (fast66).

Why. Farsight v53 wins a fifth of its arena games within twelve plies with an unseen queen (2026-12-05, 35 of its
latest 176 games, ten victims, three of our four games), and our own lines do the same to v11 (`release/v12-rc2`).
v11's own log shows two ways it falls:

1. It takes the risk. After 1.d4 d5 2.c4 e6 3.Qb3 4.Qe3 5.cxd5 its king check put the chance that the e-file is
   covered at 2.7 to 3.2% of the belief, a move without risk was on the list, and it retook with the e-pawn. The
   check replaces a move only when the search understated its risk by FOW_KING_GAP (2 points) and a safer move
   re-reads that much better. The belief is right about what is possible and wrong about how often: an opponent
   that plays these lines is there every time.
2. It cannot parry. After 1.d4 c5 2.d5 e6 3.e4 exd5 4.exd5 two unseen checks are possible, from a5 and on the
   e-file, and no move answers both. The king check only looks one move ahead (is the king lost right after our
   move), so 4.exd5 carries no risk; a move later the least risk on the list is the weight of the less likely
   check, and that is the one a line player gives.

What. All in the king check of brain.cpp, in our own turns 1 to FOW_KING_OPENING (0, the default, switches all of
it off and the worker is fast66):

- FOW_KING_OPENING_AVERSION=A (default 10): the extra cost per unit chance of losing the king at once, as
  FOW_KING_AVERSION but only in those turns; FOW_KING_OPENING_GAP=g (default 0.003) replaces FOW_KING_GAP there.
  A searched move with a chance of g or more is replaced by a safer one that re-reads better.
- FOW_KING_TRAP=k (default 0, off): k times a move's trap exposure is added to its chance. The exposure of a move
  is measured over the belief (by weight, at most FOW_KING_TRAP_BOARDS boards, evenly spaced): on each board,
  after our move, every opponent move that attacks our king with men none of which we would then see is an
  unseen check; a reply answers a board if it leaves the king safe after every unseen check of that board; the
  exposure is the weight of the boards with an unseen check minus the largest weight one single reply answers.
  It is zero when one move covers every line (a single open diagonal), and close to one when two lines are open
  and the opponent can reach both. It is measured for the searched move first and for the others only when that
  is 0.01 or more (best value first, until 0.3 s have passed; a move not reached is given the searched move's
  exposure).

Metrics: kingOpening, kingTrap (searched move), kingTrapBest, kingTrapScanned, kingTrapSeconds.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('        if(total>0.)for(auto& x:loss)x/=total;\n'
     '        return loss;\n'
     '    }\n'
     '    uint64_t generation=0,iterations=0,expansions=0,step=0;\n',
     '        if(total>0.)for(auto& x:loss)x/=total;\n'
     '        return loss;\n'
     '    }\n'
     '    // Trap exposure (FOW_KING_TRAP, see trap_install.py). For each listed root move: the weight share of the\n'
     '    // boards on which the opponent can then give a check we would not see, less the largest share a single\n'
     '    // reply of ours answers (we cannot tell the boards apart, the opponent picks the check). -1: not measured.\n'
     '    Vec trap_exposure(const Pool& belief,const std::vector<size_t>& which,size_t limit,double deadline,size_t& scanned) const {\n'
     '        Vec out(root_actions.size(),-1.);scanned=0;\n'
     '        const bool weighted=belief.weights.size()==belief.states.size();\n'
     '        const size_t stride=std::max<size_t>(1,limit?(belief.states.size()+limit-1)/limit:1);\n'
     '        std::vector<double> answered(4096);std::vector<uint16_t> good,safe,both;std::vector<State> checks;\n'
     '        for(size_t a:which){\n'
     '            if(a>=root_actions.size()||now()>=deadline)break;\n'
     '            std::fill(answered.begin(),answered.end(),0.);double open=0.,total=0.;size_t count=0;\n'
     '            for(size_t i=0;i<belief.states.size();i+=stride){\n'
     '                if((count&31)==0&&now()>=deadline)break;\n'
     '                const double w=weighted?belief.weights[i]:1.;\n'
     '                if(w<=0.)continue;\n'
     '                const State& s=belief.states[i];\n'
     '                if(!(s.colors[me]&bit(root_actions[a].from))||s.turn!=me)continue;\n'
     '                total+=w;count++;\n'
     '                const State after=::apply(s,root_actions[a]);\n'
     '                const U king=after.pieces[5]&after.colors[me];\n'
     '                if(!king||attacked(after,__builtin_ctzll(king),!me))continue;   // lost at once: the king check counts it\n'
     '                checks.clear();\n'
     '                ::moves(after,!me,[&](Move r){\n'
     '                    State next=::apply(after,r);\n'
     '                    if((next.pieces[5]&next.colors[me])&&silent_attack_on(next,me))checks.push_back(next);\n'
     '                });\n'
     '                if(checks.empty())continue;\n'
     '                open+=w;bool first=true;good.clear();\n'
     '                for(const State& c:checks){\n'
     '                    safe.clear();\n'
     '                    ::moves(c,me,[&](Move r){\n'
     '                        const State reply=::apply(c,r);\n'
     '                        const U k=reply.pieces[5]&reply.colors[me];\n'
     '                        if(k&&!attacked(reply,__builtin_ctzll(k),!me))safe.push_back(uint16_t(r.from*64+r.to));\n'
     '                    });\n'
     '                    std::sort(safe.begin(),safe.end());\n'
     '                    if(first){good=safe;first=false;}\n'
     '                    else{\n'
     '                        both.clear();size_t x=0,y=0;\n'
     '                        while(x<good.size()&&y<safe.size()){\n'
     '                            if(good[x]<safe[y])x++;else if(safe[y]<good[x])y++;else{both.push_back(good[x]);x++;y++;}\n'
     '                        }\n'
     '                        good.swap(both);\n'
     '                    }\n'
     '                    if(good.empty())break;\n'
     '                }\n'
     '                uint16_t last=65535;\n'
     '                for(uint16_t g:good)if(g!=last){answered[g]+=w;last=g;}\n'
     '            }\n'
     '            if(a==which.front())scanned=count;\n'
     '            if(total>0.){double best=0.;for(double x:answered)best=std::max(best,x);out[a]=std::max(0.,(open-best)/total);}\n'
     '        }\n'
     '        return out;\n'
     '    }\n'
     '    uint64_t generation=0,iterations=0,expansions=0,step=0;\n', 1),
]
BRAIN = [
    ('        const double king_self=setting("FOW_KING_SELF",0.);\n',
     '        const double king_self=setting("FOW_KING_SELF",0.);\n'
     '        // In our own turns 1 to FOW_KING_OPENING: its own aversion and gap, and the trap exposure (trap_install.py).\n'
     '        const double king_open_turns=setting("FOW_KING_OPENING",0.),king_open_aversion=setting("FOW_KING_OPENING_AVERSION",10.);\n'
     '        const double king_open_gap=setting("FOW_KING_OPENING_GAP",.003),king_trap=setting("FOW_KING_TRAP",0.);\n'
     '        const size_t king_trap_boards=size_t(setting("FOW_KING_TRAP_BOARDS",2000.));\n', 1),
    ('                    auto risk=[&](size_t a){return king_pessimist?std::max(whole[a],sample[a]):whole[a];};\n',
     '                    const bool king_opening=king_open_turns>0.&&double(seq)<=king_open_turns;\n'
     '                    const double aversion_now=king_opening?std::max(king_aversion,king_open_aversion):king_aversion;\n'
     '                    const double gap_now=king_opening?std::min(king_gap,king_open_gap):king_gap;\n'
     '                    Vec trap(whole.size(),0.);size_t trap_scanned=0;double trap_seconds=0.;\n'
     '                    if(king_opening&&king_trap>0.&&bot->search->root_choice<actions.size()&&scanned){\n'
     '                        const double trap_start=now(),trap_until=std::max(now()+.01,std::min(deadline-.05,now()+.3));\n'
     '                        const size_t first=bot->search->root_choice;\n'
     '                        Vec measured=bot->search->trap_exposure(bot->belief,std::vector<size_t>{first},king_trap_boards,trap_until,trap_scanned);\n'
     '                        const double mine=std::max(0.,measured[first]);trap[first]=mine;\n'
     '                        if(mine>=.01){\n'
     '                            std::vector<size_t> others;for(size_t a=0;a<actions.size();a++)if(a!=first)others.push_back(a);\n'
     '                            std::sort(others.begin(),others.end(),[&](size_t x,size_t y){return value[x]>value[y];});\n'
     '                            size_t ignored=0;measured=bot->search->trap_exposure(bot->belief,others,king_trap_boards,trap_until,ignored);\n'
     '                            for(size_t a:others)trap[a]=measured[a]<0.?mine:measured[a];\n'
     '                        }\n'
     '                        trap_seconds=now()-trap_start;\n'
     '                    }\n'
     '                    auto risk=[&](size_t a){return std::min(1.,(king_pessimist?std::max(whole[a],sample[a]):whole[a])+king_trap*trap[a]);};\n', 1),
    ('                        return -risk(a)+(1.-risk(a))*rest-king_aversion*risk(a)-king_self*excess(a);\n',
     '                        return -risk(a)+(1.-risk(a))*rest-aversion_now*risk(a)-king_self*excess(a);\n', 1),
    ('                        const bool understated=whole[searched]-sample[searched]>=king_gap;\n',
     '                        const bool understated=whole[searched]-sample[searched]>=gap_now;\n', 1),
    ('                        const bool plain_rule=king_aversion<=0.&&!king_pessimist;\n',
     '                        const bool plain_rule=aversion_now<=0.&&!king_pessimist;\n', 1),
    ('                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+king_gap\n'
     '                            &&(plain_rule?(understated||self_rule):(risk(searched)>=king_gap&&risk(best)<risk(searched)));\n',
     '                        const bool replace=king_check>0.&&best!=searched&&reread(best)>reread(searched)+gap_now\n'
     '                            &&(plain_rule?(understated||self_rule):(risk(searched)>=gap_now&&risk(best)<risk(searched)));\n', 1),
    ('                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);\n',
     '                        m.flag("kingUnderstated",understated);m.flag("kingOverride",replace);\n'
     '                        if(king_opening){m.flag("kingOpening",true);m.set("kingTrap",trap[searched]);m.set("kingTrapBest",trap[best]);\n'
     '                            m.set("kingTrapScanned",trap_scanned);m.set("kingTrapSeconds",trap_seconds);}\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    check = '--check' in sys.argv
    bad, texts = 0, {}
    for name, edits in (('search.hpp', SEARCH), ('brain.cpp', BRAIN)):
        text = (native / name).read_text()
        for old, new, count in edits:
            if text.count(old) != count:
                bad += 1
                print(f'{name}: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
            text = text.replace(old, new)
        texts[name] = text
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if check:
        print('all edits apply')
        return
    for name, text in texts.items():
        (native / name).write_text(text)
    print('fast67 edits written')


if __name__ == '__main__':
    main()
