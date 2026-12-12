#pragma once
#include <fcntl.h>
#include <sys/socket.h>

namespace phase_lab {
class Channel {
    int fd = -1;
    bool white;
    uint64_t fingerprint = 14695981039346656037ULL;
    void byte(unsigned char value) { fingerprint = (fingerprint ^ value) * 1099511628211ULL; }
public:
    Channel(bool candidate, bool side): white(side) {
        const char* setting = std::getenv("FOW_LAB_PHASE_FD");
        if (!candidate || !setting) return;
        char* tail = nullptr;
        long value = std::strtol(setting, &tail, 10);
        if (!*setting || *tail || value < 3 || value > INT_MAX)
            throw std::runtime_error("Invalid private phase channel");
        fd = static_cast<int>(value);
        int flags = fcntl(fd, F_GETFD);
        if (flags < 0 || fcntl(fd, F_SETFD, flags | FD_CLOEXEC) < 0)
            throw std::runtime_error("Private phase channel unavailable");
    }
    void consume(char type, const std::string& value) {
        if (fd < 0) return;
        byte(type);
        for (unsigned char c : value) byte(c);
        byte('\n');
    }
    void publish(size_t turn, size_t boards) const {
        if (fd < 0) return;
        char packet[120];
        int n = std::snprintf(packet, sizeof(packet), "beliefReady %c %zu %016llx %zu",
                              white ? 'w' : 'b', turn, static_cast<unsigned long long>(fingerprint), boards);
        if (n > 0 && static_cast<size_t>(n) < sizeof(packet))
            (void)send(fd, packet, n, MSG_DONTWAIT | MSG_NOSIGNAL);
    }
};
}

