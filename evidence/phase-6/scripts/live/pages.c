// SPDX-License-Identifier: Apache-2.0
// Store one byte on each of 20,000 new 4 KiB pages. The argument is the
// second to start at, or 0 for at once: a return takes a marked guest's
// clock back, so such a guest cannot wait for the host's time.
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>

// Unlike assert, this stays in every build mode.
#define check(ok) do { if (!(ok)) { perror(#ok); exit(1); } } while (0)

enum { PAGES = 20000, SIZE = 4096 };

static int64_t ns(void)
{
    struct timespec t;
    check(!clock_gettime(CLOCK_REALTIME, &t));
    return t.tv_sec * INT64_C(1000000000) + t.tv_nsec;
}

int main(int argc, char **argv)
{
    check(argc == 2);
    struct timespec at = {.tv_sec = strtoll(argv[1], NULL, 10)};
    unsigned char *mem = mmap(NULL, PAGES * SIZE, PROT_READ | PROT_WRITE,
                              MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);
    check(mem != MAP_FAILED);
    // A kernel without huge pages refuses this with EINVAL.
    check(!madvise(mem, PAGES * SIZE, MADV_NOHUGEPAGE) || errno == EINVAL);
    if (at.tv_sec) {
        check(ns() < at.tv_sec * INT64_C(1000000000)); // a late start is no result
        while (clock_nanosleep(CLOCK_REALTIME, TIMER_ABSTIME, &at, NULL) == EINTR)
            ;
    }
    for (int pass = 1; pass <= 2; pass++) {
        int64_t start = ns();
        for (int i = 0; i < PAGES; i++)
            ((volatile unsigned char *)mem)[i * SIZE] = pass;
        printf("%d %" PRId64 " %" PRId64 "\n", pass, start, ns());
    }
    for (int i = 0; i < PAGES; i++)
        check(mem[i * SIZE] == 2);
}
