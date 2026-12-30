/* A session that can notice a stale address translation.
 *
 * At the mark, page i of a region shows page i of a file. Each request
 * reads the region first, then moves every page one place on and reads it
 * again, so that the processor remembers the moved addresses. A return
 * puts the page tables back. If the processor kept an old translation,
 * the next request finds the wrong number in a page.
 *
 * Usage: remap SOCKET, asked with `mulligan-agent request SOCKET TEXT`. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

enum { N = 256, PAGE = 4096 };
static char *region;
static int file;

static void need(int ok, const char *what) {
    if (!ok) {
        perror(what);
        exit(1);
    }
}

static void show(int at, int from, int count) {
    void *p = mmap(region + (long)at * PAGE, (size_t)count * PAGE, PROT_READ,
                   MAP_SHARED | MAP_FIXED | MAP_POPULATE, file, (off_t)from * PAGE);
    need(p != MAP_FAILED, "mmap");
}

/* How many pages do not show the number that the page tables promise. */
static int wrong(int moved) {
    int bad = 0;
    for (int i = 0; i < N; i++)
        bad += *(volatile uint64_t *)(region + (long)i * PAGE) != (uint64_t)((i + moved) % N);
    return bad;
}

int main(int argc, char **argv) {
    struct sockaddr_un name = {.sun_family = AF_UNIX};
    char text[64], reply[160];
    need(argc == 2 && strlen(argv[1]) < sizeof name.sun_path, "usage: remap SOCKET");
    strcpy(name.sun_path, argv[1]);
    file = memfd_create("remap", 0);
    need(file >= 0 && ftruncate(file, (off_t)N * PAGE) == 0, "memfd");
    for (uint64_t i = 0; i < N; i++)
        need(pwrite(file, &i, sizeof i, (off_t)i * PAGE) == sizeof i, "pwrite");
    region = mmap(NULL, (size_t)N * PAGE, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    need(region != MAP_FAILED, "region");
    show(0, 0, N);
    need(wrong(0) == 0, "region before the mark");
    int server = socket(AF_UNIX, SOCK_STREAM, 0);
    need(server >= 0 && bind(server, (void *)&name, sizeof name) == 0 && listen(server, 1) == 0, "socket");
    for (;;) {
        int peer = accept(server, NULL, NULL);
        /* Before anything else, look through what the processor kept. */
        int stale = wrong(0);
        need(peer >= 0, "accept");
        size_t n = 0;
        ssize_t got;
        while ((got = read(peer, text + n, sizeof text - 1 - n)) > 0) n += (size_t)got;
        text[n] = 0;
        show(0, 1, N - 1);
        show(N - 1, 0, 1);
        int moved = wrong(1);
        int size = snprintf(reply, sizeof reply, "job %s stale %d moved %d of %d\n", text, stale, moved, N);
        need(write(peer, reply, (size_t)size) == size, "write");
        moved = wrong(1);
        close(peer);
    }
}
