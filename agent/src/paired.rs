//! Check two distant translations on every return while CPU 1 stays busy.
use std::fs::File;
use std::os::fd::{AsRawFd, FromRawFd};
use std::os::unix::fs::FileExt;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

static TICKS: AtomicU64 = AtomicU64::new(0);
const GAP: usize = 2 << 20;

fn pin(cpu: usize) {
    // SAFETY: the set is initialized locally, and the syscall copies it.
    unsafe {
        let mut set = std::mem::zeroed::<libc::cpu_set_t>();
        libc::CPU_ZERO(&mut set);
        libc::CPU_SET(cpu, &mut set);
        assert_eq!(libc::sched_setaffinity(0, size_of_val(&set), &set), 0);
        assert_eq!(libc::sched_getcpu(), cpu as i32);
    }
}

fn progress() {
    let first = TICKS.load(Ordering::Acquire);
    let end = Instant::now() + Duration::from_secs(10);
    while first == TICKS.load(Ordering::Acquire) {
        assert!(Instant::now() < end, "CPU 1 stopped");
        std::hint::spin_loop();
    }
}

pub struct Pair {
    file: File,
    base: *mut libc::c_void,
}

impl Pair {
    pub fn prepare() -> Self {
        pin(0);
        std::thread::spawn(|| {
            pin(1);
            loop {
                for _ in 0..256 {
                    std::hint::spin_loop();
                }
                TICKS.fetch_add(1, Ordering::Release);
            }
        });
        progress();
        // SAFETY: constant name, no incoming descriptor.
        let fd = unsafe { libc::memfd_create(c"paired".as_ptr(), libc::MFD_CLOEXEC) };
        assert!(fd >= 0);
        // SAFETY: sole owner of the fresh descriptor.
        let file = unsafe { File::from_raw_fd(fd) };
        file.set_len(8192).unwrap();
        file.write_all_at(&[37], 0).unwrap();
        file.write_all_at(&[81], 4096).unwrap();
        // SAFETY: reserve an unused address range for this guest process only.
        let base = unsafe {
            libc::mmap(
                std::ptr::null_mut(),
                GAP + 4096,
                libc::PROT_NONE,
                libc::MAP_PRIVATE | libc::MAP_ANONYMOUS,
                -1,
                0,
            )
        };
        assert_ne!(base, libc::MAP_FAILED);
        let pair = Self { file, base };
        pair.map(false);
        println!("PAIRED agent=0 busy=1 mapped=2");
        pair
    }

    fn check(&self, index: usize, second: bool) {
        // SAFETY: each of the two page-aligned offsets has a live, readable mapping.
        let byte = unsafe { self.base.cast::<u8>().add(index * GAP).read_volatile() };
        assert_eq!(byte, if second { 81 } else { 37 }, "stale page translation");
    }

    fn map(&self, reverse: bool) {
        for index in 0..2 {
            let second = (index == 1) ^ reverse;
            // SAFETY: replace only one page of our own reservation. No references
            // into it survive the syscall. This thread owns both mappings.
            unsafe {
                let at = self.base.add(index * GAP);
                let got = libc::mmap(
                    at,
                    4096,
                    libc::PROT_READ,
                    libc::MAP_FIXED | libc::MAP_SHARED,
                    self.file.as_raw_fd(),
                    if second { 4096 } else { 0 },
                );
                assert_eq!(got, at);
            }
            self.check(index, second);
        }
    }

    pub fn returned(&self) {
        self.check(0, false);
        self.check(1, true);
        self.map(true);
        progress();
    }
}

impl Drop for Pair {
    fn drop(&mut self) {
        // SAFETY: matches the private reservation including both replacements.
        unsafe {
            libc::munmap(self.base, GAP + 4096);
        }
    }
}
