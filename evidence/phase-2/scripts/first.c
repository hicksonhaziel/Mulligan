// SPDX-License-Identifier: Apache-2.0
// A bare KVM guest stores a byte per page in 64 MiB, twice. No host module.
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/kvm.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define MIB (1024 * 1024)

static uint64_t ns(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC_RAW, &t));
    return t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

int main(void)
{
    int k = open("/dev/kvm", O_RDWR);
    int vm = ioctl(k, KVM_CREATE_VM, 0);
    int cpu = ioctl(vm, KVM_CREATE_VCPU, 0);
    assert(k >= 0 && vm >= 0 && cpu >= 0);
    int size = ioctl(k, KVM_GET_VCPU_MMAP_SIZE, 0);
    assert(size > 0);
    struct kvm_run *run = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, cpu, 0);
    unsigned char *ram = mmap(NULL, 65*MIB, PROT_READ | PROT_WRITE,
                              MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);
    assert(run != MAP_FAILED && ram != MAP_FAILED);
    assert(!madvise(ram, 65*MIB, MADV_NOHUGEPAGE));
    struct kvm_userspace_memory_region m = {.memory_size=65*MIB, .userspace_addr=(uintptr_t)ram};
    assert(!ioctl(vm, KVM_SET_USER_MEMORY_REGION, &m));
    struct kvm_sregs s;
    assert(!ioctl(cpu, KVM_GET_SREGS, &s));
    s.cs.base = s.cs.selector = 0;
    s.ds.limit = UINT32_MAX;
    s.ds.g = 1;
    assert(!ioctl(cpu, KVM_SET_SREGS, &s));
    struct kvm_regs regs = {.rflags=2};
    assert(!ioctl(cpu, KVM_SET_REGS, &regs));
    const unsigned char code[] = {
        0xe6,0x81,                    // OUT before starting the timer
        0x66,0xbf,0,0,0x10,0,        // EDI = 1 MiB
        0x66,0xb9,0,0x40,0,0,        // ECX = 16384
        0x67,0xc6,0x07,0x5a,         // store at DS:EDI
        0x66,0x81,0xc7,0,0x10,0,0,   // add 4096 to EDI
        0x67,0xe2,0xf2,              // loop over pages
        0xeb,0xe2                     // start again
    };
    memcpy(ram, code, sizeof(code));
    for (int pass = 0; pass <= 2; pass++) {
        uint64_t start = ns();
        assert(!ioctl(cpu, KVM_RUN, 0));
        uint64_t elapsed = ns() - start;
        assert(run->exit_reason == KVM_EXIT_IO && run->io.port == 0x81);
        if (pass)
            printf("pass=%d pages=16384 ns=%" PRIu64 "\n", pass, elapsed);
    }
    for (size_t i = MIB; i < 65*MIB; i += 4096)
        assert(ram[i] == 0x5a);
    puts("verified every page");
}
