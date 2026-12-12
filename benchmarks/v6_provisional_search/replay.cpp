#include "preview.hpp"
#include <future>
#ifdef __linux__
#include <sched.h>
#endif

using namespace preview;

static void pin(int cpu) {
#ifdef __linux__
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu,&set);
    if (sched_setaffinity(0,sizeof(set),&set)) throw std::runtime_error("Cannot pin replay worker");
#else
    (void)cpu;
#endif
}

static bool update(Pool& pool, const Packet& packet) {
    if (packet.previous!="-" && fb_move(&pool,packet.previous.c_str())) throw std::runtime_error(pool.error);
    for (const auto& view : packet.views) {
        if (fb_observe(&pool,view.c_str(),0.)) {
            if (pool.error!="empty") throw std::runtime_error(pool.error);
            pool.states.clear();
            return false;
        }
    }
    return true;
}

static size_t exposure(const std::vector<State>& boards, Move move) {
    size_t lost=0;
    for (const auto& board:boards) {
        const State child=apply(board,move);
        if (!survived(child,board.turn) && (child.pieces[5]&child.colors[!board.turn])) ++lost;
    }
    return lost;
}

int main(int argc,char** argv) {
    try {
        if (argc!=6) throw std::runtime_error("side seed engine coordinator-cpu helper-cpu");
        initialize();
        const bool side=std::string(argv[1])=="white";
        const auto seed=std::stoull(argv[2]);
        const int main_cpu=std::stoi(argv[4]), helper_cpu=std::stoi(argv[5]);
        pin(helper_cpu);  // The UCI subprocess inherits this physical core.
        Shadow helper(side,seed,argv[3]);
        pin(main_cpu);
        Pool full(side,4000000);
        full.overflow_sample=262144;
        full.spare_limit=262144;
        full.overflow_seed=seed;
        size_t lines, expected;
        if (!(std::cin>>lines>>expected)) throw std::runtime_error("Missing prefix");
        std::string line;
        std::getline(std::cin,line);
        for (size_t i=0;i<lines;++i) {
            if (!std::getline(std::cin,line)) throw std::runtime_error("Short prefix");
            const bool own=line.rfind("move ",0)==0;
            const std::string value=own?line.substr(5):line;
            if (own?fb_move(&full,value.c_str()):fb_observe(&full,value.c_str(),0.))
                throw std::runtime_error("Invalid registered prefix "+full.error);
            helper.remember((own?"a:":"o:")+value);
        }
        if (full.states.size()!=expected) throw std::runtime_error("Archived parent count mismatch");
        bool first=true,full_live=true;
        double anchor_cost=0.;
        size_t turns=0;
        while (std::getline(std::cin,line) && line!="end") {
            Packet packet;
            size_t count;
            std::istringstream fields(line);
            if (!(fields>>packet.turn>>packet.previous>>packet.bank>>count) || count>2)
                throw std::runtime_error("Invalid private packet");
            for (size_t i=0;i<count;++i) {
                if (!std::getline(std::cin,line) || line.size()!=64) throw std::runtime_error("Invalid view");
                packet.views.push_back(line);
            }
            const auto started=now();
            if (first) {
                helper.anchor(full);
                anchor_cost=now()-started;
                first=false;
            }
            auto early=std::async(std::launch::async,[&] {
                pin(helper_cpu);
                return helper.play(packet,started);
            });
            if (full_live) full_live=update(full,packet);
            const double complete_time=now()-started;
            auto answer=early.get();
            auto& m=answer.metrics;
            m.set("anchorSeconds",turns==0?anchor_cost:0.);
            m.set("fullSeconds",complete_time);
            m.set("fullCount",full.states.size());
            m.set("overflows",full.overflow_updates);
            m.fields["roots"]="[";
            for (size_t i=0;i<answer.roots.size();++i)
                m.fields["roots"]+=(i?",":"")+quote(to_fen(answer.roots[i]));
            m.fields["roots"]+="]";
            // The proposal is already complete before receiving the comparator.
            if (!std::getline(std::cin,line) || line.rfind("grade ",0)!=0)
                throw std::runtime_error("Missing post-decision comparator");
            auto standby=parse_move(line.substr(6));
            m.set("referenceExposed",exposure(full.states,standby));
            if (!answer.move.empty()) {
                auto selected=parse_move(answer.move);
                m.set("chosenExposed",exposure(full.states,selected));
                m.set("sampleExposed",exposure(answer.roots,selected));
            }
            std::cout<<m.json()<<std::endl;
            ++turns;
        }
        if (!turns) throw std::runtime_error("No target turns");
    } catch (const std::exception& e) {
        std::cerr<<e.what()<<std::endl;
        return 1;
    }
}

