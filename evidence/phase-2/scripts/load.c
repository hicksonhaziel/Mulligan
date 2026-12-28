// SPDX-License-Identifier: Apache-2.0
// PID 1 for the read-only lab guest. Both connections predate the mark.
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <net/if.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <sys/timerfd.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

static void check(int ok, const char *name)
{
    if (!ok) {
        dprintf(2, "COUNTER ERROR %s errno=%d\n", name, errno);
        _exit(1);
    }
}

static int local[2], tcp[2], disk, timer;
static _Alignas(4096) unsigned char page[4096];
static volatile unsigned char *arena;

static void connect_peers(void)
{
    check(socketpair(AF_UNIX, SOCK_STREAM, 0, local) == 0, "socketpair");
    int server = socket(AF_INET, SOCK_STREAM, 0);
    struct ifreq lo = {.ifr_name = "lo", .ifr_flags = IFF_UP};
    check(ioctl(server, SIOCSIFFLAGS, &lo) == 0, "loopback");
    struct sockaddr_in addr = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    socklen_t len = sizeof(addr);
    check(bind(server, (struct sockaddr *)&addr, len) == 0, "bind");
    check(getsockname(server, (struct sockaddr *)&addr, &len) == 0, "port");
    check(listen(server, 1) == 0, "listen");
    tcp[0] = socket(AF_INET, SOCK_STREAM, 0);
    check(connect(tcp[0], (struct sockaddr *)&addr, len) == 0, "connect");
    tcp[1] = accept(server, NULL, NULL);
    check(tcp[1] >= 0, "accept");
    close(server);
}

static void exchange(int pair[2], uint32_t value)
{
    uint32_t got;
    for (int i = 0; i < 2; i++) {
        check(send(pair[i], &value, sizeof(value), MSG_NOSIGNAL) == sizeof(value), "send");
        check(recv(pair[1-i], &got, sizeof(got), MSG_WAITALL) == sizeof(got)
              && got == value, "stale socket data");
        value ^= 0x13579bdf;
    }
}

static void work(unsigned n)
{
    exchange(tcp, n);
    exchange(local, n);
    check(pread(disk, page, sizeof(page), 4096 * (n % 512)) == sizeof(page), "direct read");
    for (size_t i = 0; i < sizeof(page); i++)
        check(page[i] == 0x5a, "disk pattern");
    arena[(n % 16) * 4096] = (unsigned char)n;
    if (n % 16 == 0) {
        check(!madvise((void *)arena, 65536, MADV_DONTNEED), "drop mappings");
        pid_t pid = fork();
        check(pid >= 0, "fork");
        if (!pid) {
            arena[4096] = 1;
            _exit(0);
        }
        int status;
        check(waitpid(pid, &status, 0) == pid && status == 0 && !arena[4096], "fork COW");
    }
}

static void end_guest(char command)
{
    if (command == 'c') {
        int fd = open("/proc/sysrq-trigger", O_WRONLY);
        check(fd >= 0 && write(fd, "c", 1) == 1, "sysrq");
    } else {
        pid_t pid = fork();
        check(pid >= 0, "power fork");
        if (!pid)
            execl("/busybox", "busybox", command == 'p' ? "poweroff" : "reboot", "-f", NULL);
        else
            waitpid(pid, NULL, 0);
    }
    check(0, "shutdown returned");
}

int main(void)
{
    struct utsname u;
    struct statvfs root;
    struct termios mode;
    check(!uname(&u), "uname");
    dprintf(1, "GUEST uname -r %s\n", u.release);
    check(!statvfs("/", &root) && (root.f_flag & ST_RDONLY), "read-only");
    check(!mount("proc", "/proc", "proc", 0, NULL), "proc");
    check(!tcgetattr(0, &mode), "console");
    cfmakeraw(&mode);
    check(!tcsetattr(0, TCSANOW, &mode), "raw mode");
    disk = open("/pattern", O_RDONLY | O_DIRECT);
    check(disk >= 0, "open pattern");
    arena = mmap(NULL, 65536, PROT_READ | PROT_WRITE, MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);
    check(arena != MAP_FAILED, "mmap");
    connect_peers();
    timer = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK);
    const struct itimerspec tick = {.it_interval.tv_nsec=1000000, .it_value.tv_nsec=1000000};
    check(!timerfd_settime(timer, 0, &tick, NULL), "arm timer");
    work(0);
    dprintf(1, "READY unix tcp direct timer fork pid=%d\n", getpid());
    unsigned n = 0;
    int busy = 0;
    uint64_t ticks = 0;
    for (;;) {
        struct pollfd in = {.fd = 0, .events = POLLIN};
        int ready = poll(&in, 1, busy ? 0 : -1);
        check(ready >= 0, "poll");
        if (ready) {
            unsigned char op;
            check(read(0, &op, 1) == 1, "command");
            if (op == 'c' || op == 'p' || op == 'r')
                end_guest(op);
            if (op == 'w') {
                busy = 1;
                work(0);
                dprintf(1, "BUSY %u\n", n);
            } else {
                uint32_t nonce;
                check(op == 'q', "opcode");
                for (size_t i = 0; i < sizeof(nonce); i++)
                    check(read(0, (unsigned char *)&nonce+i, 1) == 1, "nonce");
                exchange(tcp, nonce);
                exchange(local, nonce);
                work(++n);
                dprintf(1, "BOTH %u %u %llu\n", nonce, n, (unsigned long long)ticks);
            }
        }
        if (busy) {
            work(++n);
            uint64_t elapsed;
            if (read(timer, &elapsed, sizeof(elapsed)) == sizeof(elapsed))
                ticks += elapsed;
            else
                check(errno == EAGAIN, "timer");
        }
    }
}
