#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;
int main() {
    initialize();
    // Both colours and each update path: an exposed last mover cannot have survived.
    for(bool white:{true,false}){
        auto s=from_fen(white?"k3r3/8/8/8/8/8/8/4K3 b - - 1 10":"4k3/8/8/8/8/8/8/K3R3 w - - 1 10");
        assert(!survived(s,white));
        Pool main(white,100);main.started=main.pending=true;main.states={s};
        auto view=observation(s,white);
        assert((fb_observe(&main,view.c_str(),0.)==0)==relax_enabled);
        ReserveHistory r(white,41);r.anchor.states={s};r.anchor.started=r.anchor.pending=true;
        r.record(false,view);
        assert((!r.cursor.find(r.anchor,r,now()+1.,1).empty())==relax_enabled);
        Pool enemy(!white,300);enemy.started=true;
        // The rook stays on the open file after the last mover advances an unrelated pawn.
        auto prior=from_fen(white?"k3r3/8/8/8/8/8/P7/4K3 w - - 0 10":"4k3/p7/8/8/8/8/8/K3R3 b - - 0 10");
        auto child=::apply(prior,parse_move(white?"a2a3":"a7a6"));
        enemy.states={prior};auto enemy_view=observation(child,!white);
        int rc=fb_observe(&enemy,enemy_view.c_str(),0.);
        bool kept=!rc && std::find(enemy.states.begin(),enemy.states.end(),child)!=enemy.states.end();
        assert(kept==relax_enabled);
        ReserveHistory er(!white,5);er.anchor.states={prior};er.anchor.started=true;
        er.record(false,enemy_view);er.cursor.sync(er.anchor,er);
        DeepFirst::Frame f{prior};er.cursor.children(f,er.cursor.ops.back());
        assert((std::find(f.next.begin(),f.next.end(),child)!=f.next.end())==relax_enabled);
    }
    Pool live(true,100);State ordinary=live.states.front();
    ReserveHistory rescue(true,7);rescue.anchor.states={ordinary};
    // 1.60 s leaves the normal admission at zero but 0.35 s for an opt-in slice.
    assert(rescue.restore(live,1.60)==idle_enabled);
    assert(rescue.idle_opportunities==1 && rescue.idle_recovered==size_t(idle_enabled));
    if(idle_enabled)assert(live.states.size()==1 && live.states[0]==ordinary);
    ReserveHistory low(true,7);low.anchor.states={ordinary};assert(!low.restore(live,.9)&&!low.idle_calls);
    ReserveHistory exhausted(true,7);exhausted.anchor.states.clear();
    assert(!exhausted.restore(live,20.) && !exhausted.idle_opportunities);
    // Native turn scheduling: different root IDs, preference threshold, replace only once.
    auto root=std::make_shared<Node>(), native=std::make_shared<Node>();
    auto best=std::make_shared<Node>(), capture=std::make_shared<Node>();
    best->value=.5;capture->value=.4;
    auto parent=from_fen("4k3/8/8/3r4/8/8/8/3RK3 w - - 0 1");
    ExchangeFrontier frontier;
    frontier.offer(root,parent,{parse_move("e1f1"),parse_move("d1d5")},{best,capture},1.,.5);
    assert(frontier.offers==1);
    NodePtr pick=native;
    assert(!frontier.select(root,pick)&&!frontier.select(root,pick)&&!frontier.select(root,pick));
    assert(frontier.select(root,pick)&&pick==capture&&frontier.pending.empty());
    capture->value=.35;
    frontier.offer(root,parent,{parse_move("d1d5")},{capture},1.,.5);
    assert(frontier.offers==1);
    std::cout<<"passed"<<std::endl;
}
