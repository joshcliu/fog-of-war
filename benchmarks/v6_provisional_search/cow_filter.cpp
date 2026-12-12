// Linux diagnostic. Fork only a quiescent, single-threaded belief owner.
#include "preview.hpp"
#include <dirent.h>
#include <sched.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <cerrno>
#include <cstdio>
#include <iostream>

using namespace preview;

static void pin_to(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (sched_setaffinity(0, sizeof(set), &set)) throw std::runtime_error("affinity");
}

static void require_quiescent() {
    auto* dir = opendir("/proc/self/task");
    if (!dir) throw std::runtime_error("missing thread table");
    size_t count = 0;
    while (auto* entry = readdir(dir)) count += entry->d_name[0] != '.';
    closedir(dir);
    if (count != 1) throw std::runtime_error("owner has active threads");
}

static std::string digest(const std::vector<State>& boards) {
    uint64_t hash = 1469598103934665603ULL;
    for (const auto& b : boards) hash = (hash ^ Hash{}(b)) * 1099511628211ULL;
    return std::to_string(hash);
}

static void advance(Pool& pool, const std::string& e) {
    const auto value = e.c_str() + 2;
    if (e.rfind("a:", 0) == 0) {
        if (fb_move(&pool, value)) throw std::runtime_error(pool.error);
    } else if (e.rfind("o:", 0) == 0) {
        if (fb_observe(&pool, value, 0.)) throw std::runtime_error(pool.error);
    } else throw std::runtime_error("unknown private event");
}

static void play_shadow(bool side, uint64_t seed, const char* engine, const Pool& pool,
                        const std::vector<std::string>& prefix, const Packet& p, double start) {
    Shadow helper(side, seed, engine);
    for (const auto& event : prefix) helper.remember(event);
    helper.anchor(pool);
    const double anchored = now() - start;
    auto result = helper.play(p, start);
    auto& row = result.metrics;
    row.set("anchorAndStartupSeconds", anchored);
    row.set("rootCount", result.roots.size());
    row.fields["privateRoots"] = "[";
    for (size_t i = 0; i < result.roots.size(); ++i)
        row.fields["privateRoots"] += (i ? "," : "") + quote(to_fen(result.roots[i]));
    row.fields["privateRoots"] += "]";
    std::cout << row.json() << std::endl;
    // Shadow's destructor stops and reaps its own evaluator before this child exits.
}

int main(int argc, char** argv) {
    try {
        if (argc != 7) throw std::runtime_error("expected side seed engine core0 core1 mode");
        pin_to(std::stoi(argv[4]));
        const bool side = std::string(argv[1]) == "white";
        const auto seed = std::stoull(argv[2]);
        const bool enabled = std::string(argv[6]) == "helper";
        initialize();
        Pool pool(side, 4000000);
        pool.spare_limit = pool.overflow_sample = 262144;
        pool.overflow_seed = seed;
        size_t count, expected;
        Packet packet{};
        if (!(std::cin >> count >> expected >> packet.turn >> packet.bank))
            throw std::runtime_error("short header");
        std::vector<std::string> prefix(count);
        for (auto& e : prefix) {
            if (!(std::cin >> e)) throw std::runtime_error("short prefix");
            advance(pool,e);
        }
        std::string first, second;
        if (!(std::cin >> packet.previous >> first >> second) || pool.states.size() != expected ||
            !pool.started || pool.pending || first.size() != 64 || second.size() != 64)
            throw std::runtime_error("invalid pre-turn boundary");
        packet.views = {first,second};
        const auto before = digest(pool.states);
        require_quiescent();
        const double start=now();
        pid_t child = -1;
        if (enabled) {
            child=fork();
            if (child<0) throw std::runtime_error("fork failed");
            if (!child) {
                try {
                    pin_to(std::stoi(argv[5]));
                    play_shadow(side,seed,argv[3],pool,prefix,packet,start);
                    std::_Exit(0);
                } catch (const std::exception& error) {
                    std::cerr << error.what() << std::endl;
                    std::_Exit(2);
                }
            }
        }
        const double returned=now()-start;
        advance(pool,"a:"+packet.previous);
        for (const auto& v:packet.views) advance(pool,"o:"+v);
        const double complete=now()-start;
        struct rusage usage{};
        struct rusage owner{};
        int status=0;
        if (enabled) {
            while (wait4(child,&status,0,&usage)<0) {
                if (errno!=EINTR) throw std::runtime_error("wait4");
            }
            if (!WIFEXITED(status) || WEXITSTATUS(status)) throw std::runtime_error("helper failed");
        }
        if (getrusage(RUSAGE_SELF,&owner)) throw std::runtime_error("getrusage");
        Metrics row;
        row.text("parentsDigest",before);
        row.text("activeDigest",digest(pool.states));
        row.text("reserveDigest",digest(pool.spare_boards));
        row.set("activeCount",pool.states.size()); row.set("reserveCount",pool.spare_boards.size());
        row.set("overflows",pool.overflow_updates);
        row.set("primarySeconds",complete); row.set("launchSeconds",returned);
        row.set("ownerMaxRSSKiB",owner.ru_maxrss); row.set("helperMaxRSSKiB",usage.ru_maxrss);
        row.set("helperMinorFaults",usage.ru_minflt);
        std::cout << row.json() << std::endl;
    } catch (const std::exception& error) {
        std::cerr << error.what() << std::endl;
        return 1;
    }
}

