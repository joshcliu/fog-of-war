#include "early_send_phase.hpp"

#include <cerrno>
#include <cstdio>
#include <new>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

using provisional::EarlySendPhase;

static void require(bool ok, const char* failure) {
    if (!ok) throw std::runtime_error(failure);
}

static int wait_for(pid_t child) {
    int status = 0;
    pid_t result;
    do { result = waitpid(child, &status, 0); } while (result < 0 && errno == EINTR);
    require(result == child && WIFEXITED(status), "child failed");
    return WEXITSTATUS(status);
}

int main() {
    void* region = mmap(nullptr, sizeof(EarlySendPhase), PROT_READ | PROT_WRITE,
                        MAP_SHARED | MAP_ANON, -1, 0);
    require(region != MAP_FAILED, "shared mapping unavailable");
    auto* phase = new (region) EarlySendPhase;

    phase->arm(1);
    require(!phase->claim_early_send(1), "unacknowledged packet allowed early send");
    require(phase->begin_update(1) && phase->finish_update(1), "full belief could not finish");
    require(!phase->claim_early_send(1), "helper displaced a completed belief");
    phase->arm(2);
    require(phase->begin_update(2) && phase->claim_early_send(2), "helper could not claim");
    require(!phase->finish_update(2) && !phase->claim_early_send(2), "second winner");
    phase->arm(3);
    require(!phase->begin_update(2), "old worker started in a new turn");
    require(phase->begin_update(3), "new turn failed to start");
    require(!phase->finish_update(2) && !phase->claim_early_send(2), "stale claim");
    require(phase->finish_update(3), "stale operation damaged current state");
    try {
        phase->arm(3);
        throw std::runtime_error("generation reuse allowed");
    } catch (const std::invalid_argument&) {}

    // Both processes race the same native transition after the pipe barrier.
    // Alternate their roles to exercise both transitions from child processes.
    for (unsigned turn = 4; turn < 68; ++turn) {
        phase->arm(turn);
        require(phase->begin_update(turn), "could not begin matched turn");
        int barrier[2];
        require(pipe(barrier) == 0, "pipe failed");
        pid_t child = fork();
        require(child >= 0, "fork failed");
        bool primary_in_child = turn % 2 == 0;
        if (child == 0) {
            close(barrier[1]);
            char start;
            ssize_t n;
            do { n = read(barrier[0], &start, 1); } while (n < 0 && errno == EINTR);
            if (n != 1) _exit(2);
            bool won = primary_in_child ? phase->finish_update(turn) : phase->claim_early_send(turn);
            _exit(won ? 1 : 0);
        }
        close(barrier[0]);
        require(write(barrier[1], "x", 1) == 1, "barrier write failed");
        close(barrier[1]);
        bool parent_won = primary_in_child ? phase->claim_early_send(turn) : phase->finish_update(turn);
        int child_won = wait_for(child);
        require(child_won <= 1 && (parent_won + child_won == 1), "missing or duplicate winner");
    }
    phase->~EarlySendPhase();
    require(munmap(region, sizeof(EarlySendPhase)) == 0, "unmap failed");
    std::puts("Passed stale-turn, duplicate-send, both arrival orders and 64 interprocess races.");
}
