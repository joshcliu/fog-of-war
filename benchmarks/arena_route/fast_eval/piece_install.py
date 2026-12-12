"""Worker fast64: a piece check over the whole belief, like the king check.

  python piece_install.py WORKER_DIR [--check]

Applied after model_cut_install.py (fast63).

Why. In the games of the roots-and-priced study the candidate loses, per 100 games, about 30 exchanges of three
points or more to a man it could not see, in positions its own search did not rate as lost (206 such decisions in
698 game sides: 136 minor pieces, 40 rooks, 22 queens). Replaying the belief update on 39 of those game sides,
the whole belief had given the attack a chance of 30% or more in most of the exchanges lost to an unseen taker
(a queen moved to a square 41% of the belief attacked; a rook left where 37% attacked it). The search sees such
a loss only on the boards it drew.

What. FOW_PIECE_CHECK (0 = off and nothing measured, the default; -1 = measure and log only; 1 = may replace
the move). After the search and the king check, for every root move, the pawns the opponent's reply can win at
once (below) are averaged over the whole belief by weight, and over the search's own boards by their prior (the
weight each stands for, before the priced choice shifts it). A move's value is re-read as its king-check
re-reading minus FOW_PIECE_UNIT (0.165, the value scale's pawn) times the pawns by which the whole belief exceeds
the search's boards (never a credit). The move standing after the king check is replaced by the move that
re-reads best when the whole belief exceeds its boards by FOW_PIECE_GAP pawns or more (0.75), the other move
re-reads better by FOW_KING_GAP, and its chance of losing the king at once is not higher by that gap.

What the reply can win at once after a move, on one board: over our men (not the king) that an enemy man
attacks on the board after the move, the largest of: the man's worth if no other man of ours guards it; else
its worth less the cheapest attacker's if that attacker is cheaper; else nothing (pawn 1, knight and bishop 3,
rook 5, queen 9). One exchange deep and blind to pins, on purpose: it is the same rule on both sides of the
comparison, and what it measures is which boards the search did not have, not the depth of its reading.

Cost. Every board when the belief has at most FOW_PIECE_CAP (3,000) boards; above that the heaviest half of the
cap for certain and every k-th of the rest counted k times; at most FOW_PIECE_SECONDS (0.15 s) a move.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    Vec root_king_sample;   // per root move: share of the search\'s own board weight on which it leaves our king capturable\n',
     '    Vec root_king_sample;   // per root move: share of the search\'s own board weight on which it leaves our king capturable\n'
     '    Vec root_piece_sample;  // per root move: pawns the reply can win at once, averaged over the search\'s own boards by their prior\n'
     '    bool piece_measure=false;\n'
     '    // The most the reply can win at once on this board after our move, in pawns (one exchange deep).\n'
     '    static double hang_after(const State& before,Move m,bool side){\n'
     '        static const double worth[6]={1.,3.,3.,5.,9.,0.},attacker[6]={0.,1.,3.,5.,9.,100.};\n'
     '        try{\n'
     '            const State s=apply(before,m);\n'
     '            const policy::Attack theirs=policy::attack_maps(s,!side),ours=policy::attack_maps(s,side);\n'
     '            double worst=0.;\n'
     '            for(int p=0;p<5;p++){\n'
     '                U men=s.pieces[p]&s.colors[side]&theirs.one;\n'
     '                while(men){\n'
     '                    const int q=pop(men);const double cheapest=attacker[theirs.lowest(q)];\n'
     '                    const double loss=!(ours.one&bit(q))?worth[p]:(cheapest<worth[p]?worth[p]-cheapest:0.);\n'
     '                    worst=std::max(worst,loss);\n'
     '                }\n'
     '            }\n'
     '            return worst;\n'
     '        }catch(const std::exception&){return 0.;}\n'
     '    }\n'
     '    // The same over the whole belief, by weight: every board up to the cap; above it the heaviest half of the cap\n'
     '    // for certain and every k-th of the rest counted k times. Stops at the deadline with what it has.\n'
     '    Vec piece_loss_shares(const Pool& belief,double deadline,size_t& scanned,size_t cap) const {\n'
     '        Vec loss(root_actions.size());double total=0.;scanned=0;\n'
     '        const size_t n=belief.states.size();const bool weighted=belief.weights.size()==n;\n'
     '        double heavy=-1.;size_t stride=1;\n'
     '        if(cap&&n>cap&&weighted){\n'
     '            std::vector<float> order(belief.weights);\n'
     '            std::nth_element(order.begin(),order.begin()+cap/2,order.end(),std::greater<float>());\n'
     '            heavy=order[cap/2];stride=std::max<size_t>(1,(n-cap/2)/std::max<size_t>(1,cap/2));\n'
     '        }else if(cap&&n>cap)stride=(n+cap-1)/cap;\n'
     '        for(size_t i=0;i<n;i++){\n'
     '            double w=weighted?belief.weights[i]:1.;\n'
     '            if(w<=0.)continue;\n'
     '            if(stride>1&&!(heavy>=0.&&w>heavy)){if(i%stride)continue;w*=double(stride);}\n'
     '            if((scanned&63)==0&&now()>=deadline)break;\n'
     '            const State& s=belief.states[i];total+=w;scanned++;\n'
     '            for(size_t a=0;a<root_actions.size();a++)loss[a]+=w*hang_after(s,root_actions[a],me);\n'
     '        }\n'
     '        if(total>0.)for(auto& x:loss)x/=total;\n'
     '        return loss;\n'
     '    }\n', 1),
    ('            for(size_t a=0;a<actual->actions.size();a++)if(policy::king_falls(s,watch,actual->actions[a],me))root_king_sample[a]+=weights[i];\n'
     '        }\n',
     '            for(size_t a=0;a<actual->actions.size();a++)if(policy::king_falls(s,watch,actual->actions[a],me))root_king_sample[a]+=weights[i];\n'
     '        }\n'
     '        root_piece_sample.clear();\n'
     '        if(piece_measure){\n'
     '            root_piece_sample.assign(actual->actions.size(),0.);double piece_total=0.;\n'
     '            for(auto& g:groups)for(size_t i=0;i<g.roots.size();i++){\n'
     '                const auto& node=g.roots[i].node;\n'
     '                if(node->histories[me]!=history||i>=g.chance.size())continue;\n'
     '                const double w=g.prior*g.chance[i];piece_total+=w;\n'
     '                for(size_t a=0;a<actual->actions.size();a++)root_piece_sample[a]+=w*hang_after(node->board,actual->actions[a],me);\n'
     '            }\n'
     '            if(piece_total>0.)for(auto& x:root_piece_sample)x/=piece_total;else root_piece_sample.clear();\n'
     '        }\n', 1),
    ('roots_even=o.roots_even;model_table=o.model_table;', 'piece_measure=o.piece_measure;roots_even=o.roots_even;model_table=o.model_table;', 1),
]
BRAIN = [
    ('        const double king_self=setting("FOW_KING_SELF",0.);\n',
     '        const double king_self=setting("FOW_KING_SELF",0.);\n'
     '        // FOW_PIECE_CHECK: the king check\'s counterpart for material (see fast_eval/piece_install.py). 0 off, -1 measure only, 1 may replace.\n'
     '        const double piece_check=setting("FOW_PIECE_CHECK",0.),piece_gap=setting("FOW_PIECE_GAP",.75),piece_unit=setting("FOW_PIECE_UNIT",.165);\n'
     '        const double piece_seconds=setting("FOW_PIECE_SECONDS",.15);const size_t piece_cap=size_t(std::max(0.,setting("FOW_PIECE_CAP",3000.)));\n', 1),
    ('bot->search->roots_even=roots_even;', 'bot->search->roots_even=roots_even;bot->search->piece_measure=piece_check!=0.;', 1),
    ('                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}\n',
     '                        if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}\n'
     '                        if(piece_check!=0.&&bot->search->root_piece_sample.size()==actions.size()){\n'
     '                            // Piece check: what the reply can win at once after each move, over the whole belief by weight,\n'
     '                            // against the same on the search\'s own boards by their prior.\n'
     '                            const size_t current=replace?best:searched;size_t piece_scanned=0;const double piece_start=now();\n'
     '                            const Vec piece_whole=bot->search->piece_loss_shares(bot->belief,std::max(now()+.01,std::min(deadline-.05,now()+piece_seconds)),piece_scanned,piece_cap);\n'
     '                            const Vec& piece_sample=bot->search->root_piece_sample;\n'
     '                            if(piece_scanned){\n'
     '                                auto piece_reread=[&](size_t a){return reread(a)-piece_unit*std::max(0.,piece_whole[a]-piece_sample[a]);};\n'
     '                                size_t piece_best=current;\n'
     '                                for(size_t a=0;a<actions.size();a++)if(piece_reread(a)>piece_reread(piece_best))piece_best=a;\n'
     '                                const bool piece_understated=piece_whole[current]-piece_sample[current]>=piece_gap;\n'
     '                                const bool piece_replace=piece_check>0.&&piece_understated&&piece_best!=current\n'
     '                                    &&piece_reread(piece_best)>piece_reread(current)+king_gap&&whole[piece_best]<=whole[current]+king_gap;\n'
     '                                m.set("pieceLossWhole",piece_whole[current]);m.set("pieceLossSample",piece_sample[current]);\n'
     '                                m.set("pieceLossBestWhole",piece_whole[piece_best]);m.set("pieceLossBestSample",piece_sample[piece_best]);\n'
     '                                m.set("pieceRereadSearched",piece_reread(current));m.set("pieceRereadBest",piece_reread(piece_best));\n'
     '                                m.set("pieceScanned",piece_scanned);m.set("pieceCheckSeconds",now()-piece_start);\n'
     '                                m.flag("pieceUnderstated",piece_understated);m.flag("pieceOverride",piece_replace);\n'
     '                                if(piece_replace){m.text("pieceSearchedMove",choice);choice=uci(actions[piece_best]);}\n'
     '                            }\n'
     '                        }\n', 1),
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
    print('fast64 edits written')


if __name__ == '__main__':
    main()
