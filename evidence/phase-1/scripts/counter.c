// SPDX-License-Identifier: Apache-2.0
// Static init and its counting child. All mutations are in tmpfs or anonymous RAM.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/statvfs.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#define WORDS (64 * 1024 * 1024 / sizeof(uint64_t))

static void require(int ok, const char *what)
{
    if (!ok) {
        dprintf(2, "COUNTER ERROR %s errno=%d\n", what, errno);
        _exit(1);
    }
}

static uint64_t now(void)
{
    struct timespec ts;
    require(!clock_gettime(CLOCK_MONOTONIC, &ts), "clock");
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static uint64_t change(volatile uint64_t *words, unsigned count)
{
    uint64_t sum = 0;
    for (size_t i = 0; i < WORDS; ++i) {
        uint64_t value = i * UINT64_C(0x9e3779b97f4a7c15) + count;
        words[i] = value;
        sum += value;
    }
    return sum;
}

static void report(volatile uint64_t *words, unsigned count, uint64_t expected)
{
    uint64_t sum = 0;
    for (size_t i = 0; i < WORDS; ++i)
        sum += words[i];
    require(sum == expected, "checksum");
    dprintf(1, "COUNT %d %u %016" PRIx64 " %" PRIu64 "\n", getpid(), count, sum, now());
}

int main(void)
{
    struct utsname u;
    struct statvfs root;
    struct termios mode;
    require(!uname(&u), "uname");
    dprintf(1, "GUEST uname -r %s\n", u.release);
    require(!statvfs("/", &root) && (root.f_flag & ST_RDONLY), "read-only root");
    require(!mount("tmpfs", "/tmp", "tmpfs", 0, "size=96m"), "tmpfs");
    require(!chdir("/tmp"), "chdir");
    require(!tcgetattr(0, &mode), "serial");
    cfmakeraw(&mode);
    require(!tcsetattr(0, TCSANOW, &mode), "serial raw");
    pid_t child = fork();
    require(child >= 0, "fork");
    if (child) {
        int status;
        waitpid(child, &status, 0);
        require(0, "counter exited");
    }
    int fd = open("state", O_RDWR | O_CREAT | O_EXCL, 0600);
    require(fd >= 0 && !ftruncate(fd, WORDS * sizeof(uint64_t)), "tmpfs file");
    volatile uint64_t *words = mmap(NULL, WORDS * sizeof(uint64_t),
                                   PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    require(words != MAP_FAILED, "mmap");
    unsigned count = 1;
    uint64_t sum = change(words, count);
    report(words, count, sum);
    for (;;) {
        char command;
        require(read(0, &command, 1) == 1, "read");
        if (command == 'w')
            sum = change(words, ++count);
        else if (command == 's') {
            uint64_t start = now();
            require(!sleep(1), "sleep");
            dprintf(1, "SLEEP %" PRIu64 "\n", now() - start);
        } else
            require(command == 'r', "unknown command");
        report(words, count, sum);
    }
}
