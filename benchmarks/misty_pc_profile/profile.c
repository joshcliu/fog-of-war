#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stddef.h>
#include <sys/time.h>
#include <time.h>
#include <ucontext.h>
#include <errno.h>

/* Own-process CPU sampling only. The signal handler does not allocate, inspect
 * memory through stack pointers, call Python, or perform I/O. x86-64 Linux is
 * the registered host. No kernel profiling permissions are needed. */
#define CAP 8192
struct point { uintptr_t pc; uint64_t monotonic_ns; };
static struct point points[CAP];
static volatile sig_atomic_t used, dropped, active;
static struct sigaction original;
static int installed;

static void sample_pc(int sig, siginfo_t *info, void *context) {
    (void)sig; (void)info;
    int saved_errno = errno;
    if (active) {
        sig_atomic_t i = used;
        if (i < CAP) {
            struct timespec now;
            clock_gettime(CLOCK_MONOTONIC, &now);
            points[i].pc = (uintptr_t)((ucontext_t *)context)->uc_mcontext.gregs[REG_RIP];
            points[i].monotonic_ns = (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
            used = i + 1;
        } else { dropped++; }
    }
    errno = saved_errno;
}

int profile_install(void) {
    if (installed) return -1;
    struct itimerval timer;
    if (getitimer(ITIMER_PROF, &timer)) return -2;
    if (timer.it_value.tv_sec || timer.it_value.tv_usec || timer.it_interval.tv_sec || timer.it_interval.tv_usec) return -3;
    if (sigaction(SIGPROF, NULL, &original)) return -4;
    if (original.sa_handler != SIG_DFL) return -5;
    struct sigaction action = {0};
    action.sa_sigaction = sample_pc;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGPROF, &action, NULL)) return -6;
    installed = 1;
    return 0;
}

int profile_begin(void) {
    if (!installed || active) return -1;
    used = 0; dropped = 0; active = 1;
    struct itimerval timer = {{0,2000},{0,2000}}; /* 500 Hz process CPU time */
    if (setitimer(ITIMER_PROF, &timer, NULL)) { active = 0; return -2; }
    return 0;
}

int profile_end(void) {
    struct itimerval timer = {0};
    active = 0;
    return setitimer(ITIMER_PROF, &timer, NULL);
}
int profile_count(void) { return used; }
int profile_dropped(void) { return dropped; }
uintptr_t profile_pc(int i) { return (i >= 0 && i < used) ? points[i].pc : 0; }
uint64_t profile_ns(int i) { return (i >= 0 && i < used) ? points[i].monotonic_ns : 0; }

int profile_close(void) {
    if (!installed) return -1;
    sigset_t set, previous;
    sigemptyset(&set); sigaddset(&set, SIGPROF);
    if (sigprocmask(SIG_BLOCK, &set, &previous)) return -2;
    int result = profile_end();
    struct timespec zero = {0};
    while (sigtimedwait(&set, NULL, &zero) >= 0) {}
    if (sigaction(SIGPROF, &original, NULL)) result = -3;
    if (sigprocmask(SIG_SETMASK, &previous, NULL)) result = -4;
    installed = 0;
    return result;
}

/* Explicit development fixture; never called from a game. */
__attribute__((noinline)) uint64_t profile_busy_fixture(uint64_t nanoseconds) {
    struct timespec start, now;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &start);
    uint64_t x=17, elapsed=0;
    do {
        for (int i=0;i<10000;i++) x=x*6364136223846793005ULL+1;
        clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &now);
        elapsed=(now.tv_sec-start.tv_sec)*1000000000ULL+now.tv_nsec-start.tv_nsec;
    } while (elapsed < nanoseconds);
    return x;
}
