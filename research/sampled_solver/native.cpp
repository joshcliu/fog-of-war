// Fixed-game dense/external-sampling ordinary CFR. No live chess integration.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using Clock = std::chrono::steady_clock;
using Vec = std::vector<double>;
static double seconds(Clock::time_point a) { return std::chrono::duration<double>(Clock::now()-a).count(); }
static void need(bool ok, const std::string& reason) { if (!ok) throw std::runtime_error(reason); }
template<class T> static T get(std::istream& in) { T x{}; need(bool(in >> x), "Truncated/invalid input"); return x; }
static void vector_json(std::ostream& out, const Vec& v) {
    out << '[';
    for (size_t i=0; i<v.size(); ++i) { if(i) out << ','; need(std::isfinite(v[i]), "Nonfinite export"); out << v[i]; }
    out << ']';
}
struct Info { int owner=0, offset=0, actions=0; };
struct Node { int info=-1, edge=0, degree=0; double leaf=0.; };
struct Game {
    std::vector<Node> nodes;
    std::vector<Info> infos;
    std::vector<int> edges, roots;
    Vec weights;
    int actions=0;
    explicit Game(const std::string& path) {
        std::ifstream in(path); need(bool(in), "Missing graph");
        need(get<std::string>(in)=="FOGCFR1", "Graph format");
        int nn=get<int>(in), ni=get<int>(in), nr=get<int>(in);
        need(nn>0 && nn<=1000000 && ni>0 && ni<=nn && nr>0 && nr<=nn, "Graph dimensions");
        for(int i=0;i<ni;++i) {
            int owner=get<int>(in), na=get<int>(in);
            need((owner==0 || owner==1) && na>0 && na<=512, "Information set shape");
            infos.push_back({owner,actions,na}); actions+=na;
        }
        for(int n=0;n<nn;++n) {
            int info=get<int>(in), degree=get<int>(in); double leaf=get<double>(in);
            need(std::isfinite(leaf) && degree>=0 && degree<=512, "Invalid node");
            need(degree ? (info>=0 && info<ni && infos[info].actions==degree) : info==-1, "Action consistency");
            Node row{info,int(edges.size()),degree,leaf};
            for(int a=0;a<degree;++a) { int c=get<int>(in); need(c>=0 && c<nn,"Child index"); edges.push_back(c); }
            nodes.push_back(row);
        }
        for(int k=0;k<nr;++k) {
            int r=get<int>(in); double w=get<double>(in);
            need(r>=0 && r<nn && std::isfinite(w) && w>0, "Root chance");
            roots.push_back(r); weights.push_back(w);
        }
        std::string extra; need(!(in>>extra), "Trailing graph input");
        double total=std::accumulate(weights.begin(),weights.end(),0.);
        need(std::isfinite(total) && total>0,"Invalid total chance");
        for(auto& w:weights) w/=total;
        std::vector<bool> seen(nn,false), recalled(ni,false);
        std::vector<std::vector<std::pair<int,int>>> recalls(ni);
        std::vector<std::pair<int,int>> history[2];
        std::function<void(int,int)> visit = [&](int n,int depth) {
            need(depth<=1024 && !seen[n], "Cycle, overlap or depth limit"); seen[n]=true;
            auto row=nodes[n]; if(!row.degree) return;
            int i=row.info, side=infos[i].owner;
            if(recalled[i]) need(recalls[i]==history[side], "Imperfect recall");
            else { recalled[i]=true; recalls[i]=history[side]; }
            for(int a=0;a<row.degree;++a) { history[side].push_back({i,a}); visit(edges[row.edge+a],depth+1); history[side].pop_back(); }
        };
        for(int r:roots) visit(r,0);
        need(std::all_of(seen.begin(),seen.end(),[](bool b){return b;}), "Unreachable graph node");
        need(std::all_of(recalled.begin(),recalled.end(),[](bool b){return b;}), "Unused information set");
    }
};

struct Solver {
    const Game& g;
    Vec regret, average, policy, delta, values;
    std::vector<uint64_t> policy_epoch, touch_epoch, choice_epoch;
    std::vector<int> touched, choices;
    uint64_t epoch=0, visits=0, rounds=0, passes[2]={0,0};
    std::mt19937_64 rng;
    bool sampled=false, instrument=false, fixed_profile=false;
    const std::vector<int>* explicit_choices=nullptr;
    double policy_seconds=0., traversal_seconds=0., commit_seconds=0.;
    uint64_t policy_builds=0;
    Solver(const Game& game,uint64_t seed,bool s,bool ins=false):g(game),
        regret(g.actions,0.),average(g.actions,0.),policy(g.actions,0.),delta(g.actions,0.),values(g.nodes.size(),0.),
        policy_epoch(g.infos.size(),0),touch_epoch(g.infos.size(),0),choice_epoch(g.infos.size(),0),choices(g.infos.size(),-1),
        rng(seed),sampled(s),instrument(ins) { touched.reserve(g.infos.size()); }
    double* strategy(int i) {
        auto inf=g.infos[i]; double* p=policy.data()+inf.offset;
        if(fixed_profile || policy_epoch[i]==epoch) return p;
        auto at=instrument ? Clock::now() : Clock::time_point{};
        double sum=0.;
        for(int a=0;a<inf.actions;++a) { p[a]=std::max(0.,regret[inf.offset+a]); sum+=p[a]; }
        for(int a=0;a<inf.actions;++a) p[a]=sum>0 ? p[a]/sum : 1./inf.actions;
        policy_epoch[i]=epoch; ++policy_builds;
        if(instrument) policy_seconds+=seconds(at);
        return p;
    }
    double* touch(int i) {
        auto inf=g.infos[i];
        if(touch_epoch[i]!=epoch) {
            touch_epoch[i]=epoch; touched.push_back(i);
            std::fill(delta.begin()+inf.offset,delta.begin()+inf.offset+inf.actions,0.);
        }
        return delta.data()+inf.offset;
    }
    double uniform() { return double(rng() >> 11) * 0x1.0p-53; }
    int draw(const double* p,int count) {
        double u=uniform(),sum=0.; int last=-1;
        for(int a=0;a<count;++a) { sum+=p[a]; if(p[a]>0) last=a; if(u<sum) return a; }
        need(last>=0,"Empty sampling distribution"); return last;
    }
    double dense_walk(int n,int side,double other_reach,double chance) {
        ++visits; auto row=g.nodes[n];
        if(!row.degree) return values[n]=(side ? row.leaf : -row.leaf);
        auto inf=g.infos[row.info]; double* p=strategy(row.info);
        bool updating=inf.owner==side; double value=0.;
        for(int a=0;a<row.degree;++a) {
            int c=g.edges[row.edge+a];
            value+=p[a]*dense_walk(c,side,updating ? other_reach : other_reach*p[a],chance);
        }
        double* d=touch(row.info);
        for(int a=0;a<row.degree;++a)
            d[a]+=chance*other_reach*(updating ? values[g.edges[row.edge+a]]-value : p[a]);
        return values[n]=value;
    }
    double sample_walk(int n,int side,double scale) {
        ++visits; auto row=g.nodes[n];
        if(!row.degree) return values[n]=(side ? row.leaf : -row.leaf);
        auto inf=g.infos[row.info]; double* p=strategy(row.info);
        if(inf.owner!=side) {
            if(choice_epoch[row.info]!=epoch) {
                choices[row.info]=explicit_choices ? explicit_choices->at(row.info) : draw(p,inf.actions);
                choice_epoch[row.info]=epoch;
            }
            int a=choices[row.info]; need(a>=0 && a<row.degree && p[a]>0,"Impossible sampled action");
            double* d=touch(row.info);
            for(int j=0;j<row.degree;++j) d[j]+=scale*p[j];
            return values[n]=sample_walk(g.edges[row.edge+a],side,scale);
        }
        double value=0.;
        for(int a=0;a<row.degree;++a) value+=p[a]*sample_walk(g.edges[row.edge+a],side,scale);
        double* d=touch(row.info);
        for(int a=0;a<row.degree;++a) d[a]+=scale*(values[g.edges[row.edge+a]]-value);
        return values[n]=value;
    }
    void pass(int side,bool commit=true,int selected=-1,double q=1.,const std::vector<int>* pure=nullptr) {
        need(side==0 || side==1,"Updater side");
        ++epoch; touched.clear(); explicit_choices=pure;
        auto at=instrument ? Clock::now() : Clock::time_point{}; double policy_before=policy_seconds;
        if(sampled) {
            if(selected<0) { selected=draw(g.weights.data(),int(g.roots.size())); q=g.weights[selected]; }
            need(selected>=0 && selected<int(g.roots.size()) && std::isfinite(q) && q>0 && q<=1,"Sampling root/probability");
            sample_walk(g.roots[selected],side,g.weights[selected]/q);
        } else {
            for(size_t k=0;k<g.roots.size();++k) dense_walk(g.roots[k],side,1.,g.weights[k]);
        }
        if(instrument) traversal_seconds+=seconds(at)-(policy_seconds-policy_before);
        at=instrument ? Clock::now() : Clock::time_point{};
        if(commit) {
            for(int i:touched) {
                auto inf=g.infos[i]; auto& target=inf.owner==side ? regret : average;
                for(int a=0;a<inf.actions;++a) target[inf.offset+a]+=delta[inf.offset+a];
            }
        }
        if(instrument) commit_seconds+=seconds(at);
        ++passes[side]; explicit_choices=nullptr;
    }
    void step() { pass(1); pass(0); ++rounds; }
    Vec average_profile() const {
        Vec result(g.actions);
        for(auto inf:g.infos) {
            double sum=0.; for(int a=0;a<inf.actions;++a) sum+=average[inf.offset+a];
            for(int a=0;a<inf.actions;++a) result[inf.offset+a]=sum>0 ? average[inf.offset+a]/sum : 1./inf.actions;
        }
        return result;
    }
    void raw_json(std::ostream& out,int side,bool state=true) const {
        Vec dr(g.actions,0.), da(g.actions,0.);
        for(int i:touched) {
            auto inf=g.infos[i]; auto& target=inf.owner==side ? dr : da;
            for(int a=0;a<inf.actions;++a) target[inf.offset+a]=delta[inf.offset+a];
        }
        out << "{\"regretDelta\":";vector_json(out,dr);out<<",\"averageDelta\":";vector_json(out,da);
        if(state) {
            out<<",\"regret\":";vector_json(out,regret);out<<",\"average\":";vector_json(out,average);
            out<<",\"profile\":";vector_json(out,average_profile());
        }
        out<<",\"visits\":"<<visits<<'}';
    }
};

int main(int argc,char** argv) {
    try {
        need(argc>=6,"Usage: graph output mode sampled seed [mode arguments]");
        auto load_at=Clock::now(); Game game(argv[1]); double load_seconds=seconds(load_at);
        need(!std::filesystem::exists(argv[2]),"Output already exists");
        std::ofstream out(argv[2]); need(bool(out),"Output unavailable"); out<<std::setprecision(17);
        std::string mode=argv[3]; bool sampled=std::stoi(argv[4])!=0; uint64_t seed=std::stoull(argv[5]);
        if(mode=="delta_batch") {
            need(argc==7,"Batch arguments");std::ifstream batch(argv[6]);int count=get<int>(batch);
            need(count>0 && count<=100000,"Batch count");out<<'[';
            for(int j=0;j<count;++j) {
                int side=get<int>(batch),k=get<int>(batch);double q=get<double>(batch);
                std::vector<int> pure(game.infos.size());for(auto& a:pure)a=get<int>(batch);
                Solver solver(game,seed,sampled);
                for(auto& p:solver.policy) {p=get<double>(batch);need(std::isfinite(p)&&p>=0,"Invalid policy");}
                for(auto inf:game.infos) {
                    double sum=0.;for(int a=0;a<inf.actions;++a)sum+=solver.policy[inf.offset+a];
                    need(std::abs(sum-1.)<1e-10,"Unnormalized policy");
                }
                solver.fixed_profile=true;solver.pass(side,false,k,q,&pure);
                if(j) {out<<',';}
                solver.raw_json(out,side,false);
            }
            out<<']';
        } else if(mode=="delta") {
            need(argc==10,"Delta arguments"); int side=std::stoi(argv[6]); Solver solver(game,seed,sampled);
            std::ifstream profile(argv[7]);
            for(auto& p:solver.policy) { p=get<double>(profile); need(std::isfinite(p) && p>=0,"Invalid policy"); }
            for(auto inf:game.infos) {
                double sum=0.; for(int a=0;a<inf.actions;++a)sum+=solver.policy[inf.offset+a];
                need(std::abs(sum-1.)<1e-10,"Unnormalized policy");
            }
            std::ifstream spec(argv[8]); int k=get<int>(spec);double q=get<double>(spec);
            std::vector<int> pure(game.infos.size()); for(auto& a:pure)a=get<int>(spec);
            need(std::string(argv[9])=="frozen-profile","Delta guard");
            solver.fixed_profile=true;solver.pass(side,false,k,q,&pure);solver.raw_json(out,side);
        } else if(mode=="trajectory") {
            need(argc==7,"Trajectory arguments"); Solver solver(game,seed,sampled);
            std::ifstream schedule(argv[6]); int count=get<int>(schedule);need(count>0 && count<=10000,"Pass count");
            out<<"[";
            for(int j=0;j<count;++j) {
                int side=get<int>(schedule),k=get<int>(schedule);double q=get<double>(schedule);
                need(side==(j%2==0 ? 1 : 0),"Alternating schedule");
                std::vector<int> pure(game.infos.size());for(auto& a:pure)a=get<int>(schedule);
                solver.pass(side,true,k,q,&pure);
                if(j)out<<',';
                solver.raw_json(out,side);
            }
            out<<']';
        } else if(mode=="work" || mode=="time") {
            need(argc>=8,"Training arguments"); bool instrument=std::stoi(argv[6])!=0;
            Solver solver(game,seed,sampled,instrument); double elapsed=0.;
            out<<"{\"sampled\":"<<(sampled?"true":"false")<<",\"seed\":"<<seed
               <<",\"instrumented\":"<<(instrument?"true":"false")<<",\"loadSeconds\":"<<load_seconds<<",\"points\":[";
            double previous=0.;
            for(int j=7;j<argc;++j) {
                double target=std::stod(argv[j]);need(std::isfinite(target) && target>previous,"Increasing positive checkpoints");previous=target;
                auto at=Clock::now();
                if(mode=="work") {
                    need(std::floor(target)==target,"Integer node work");
                    while(double(solver.visits)<target)solver.step();
                } else {
                    while(elapsed+seconds(at)<target) {
                        // Same amortized deadline check for both native arms.
                        for(int batch=0;batch<16;++batch)solver.step();
                    }
                }
                elapsed+=seconds(at);
                auto export_at=Clock::now(); auto profile=solver.average_profile();double export_seconds=seconds(export_at);
                if(j>7)out<<',';
                out<<"{\"target\":"<<target<<",\"visits\":"<<solver.visits<<",\"rounds\":"<<solver.rounds
                   <<",\"playerPasses\":["<<solver.passes[0]<<','<<solver.passes[1]<<"],\"solveSeconds\":"<<elapsed
                   <<",\"readoutSeconds\":"<<export_seconds<<",\"policyBuilds\":"<<solver.policy_builds
                   <<",\"policySeconds\":"<<solver.policy_seconds<<",\"traversalSeconds\":"<<solver.traversal_seconds
                   <<",\"commitSeconds\":"<<solver.commit_seconds<<",\"profile\":";
                vector_json(out,profile);out<<'}';
            }
            out<<"]}";
        } else throw std::runtime_error("Unknown mode");
        out<<'\n';need(bool(out),"Output write failed");return 0;
    } catch(const std::exception& e) {std::cerr<<"native_solver_error: "<<e.what()<<'\n';return 2;}
}
