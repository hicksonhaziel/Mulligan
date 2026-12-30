//! Shared x86-64 notebook. All offsets are bytes. Each side writes whole
//! aligned words, publishes last, and reads the other side only after acquire.
use std::fs::File;
use std::io;
use std::os::fd::{AsRawFd, FromRawFd};
use std::ptr::NonNull;
use std::sync::atomic::{
    AtomicU64,
    Ordering::{Acquire, Release},
};

pub const SIZE: usize = 4 << 20;
pub const ADDRESS: u64 = 0xe020_0000;
pub const BELL: u16 = 0x5100;
const MAGIC: u64 = u64::from_le_bytes(*b"MULLIGAN");
const VERSION: u64 = 3;
mod command;
mod progress;
pub use command::Job;
const EPOCH: usize = 64;
const STATE: usize = 128;
const RECORD: usize = 192;
const JOB: usize = 4096;
const RING: usize = 65536;
pub const LIMIT: usize = 256 * 1024;
pub const READY: u64 = 1;
pub const RUNNING: u64 = 2;
pub const DONE: u64 = 3;
pub const WRITING: u64 = 4;

#[repr(u64)]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Task {
    Echo = 1,
    Panic = 2,
    Kill = 3,
    Silent = 4,
    Double = 5,
    Stop = 6,
    Fail = 7,
    Empty = 8,
    Long = 9,
    BadBell = 10,
    Command = 11,
}
impl Task {
    pub fn decode(n: u64) -> Option<Self> {
        [
            Self::Echo,
            Self::Panic,
            Self::Kill,
            Self::Silent,
            Self::Double,
            Self::Stop,
            Self::Fail,
            Self::Empty,
            Self::Long,
            Self::BadBell,
            Self::Command,
        ]
        .into_iter()
        .find(|t| *t as u64 == n)
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct Record {
    pub status: u64,
    pub output: Vec<u8>,
    pub omitted: u64,
}

fn checksum(epoch: u64, seq: u64, status: u64, omitted: u64, bytes: &[u8]) -> u64 {
    let mut crc = crc32fast::Hasher::new();
    for n in [epoch, seq, status, omitted, bytes.len() as u64] {
        crc.update(&n.to_le_bytes());
    }
    crc.update(bytes);
    u64::from(crc.finalize())
}

pub struct Book(NonNull<u8>);
impl Book {
    pub fn new_file() -> io::Result<File> {
        // SAFETY: static NUL-terminated name. Only a successful fd is owned.
        let fd = unsafe {
            libc::memfd_create(
                c"mulligan-notebook".as_ptr(),
                libc::MFD_CLOEXEC | libc::MFD_ALLOW_SEALING,
            )
        };
        if fd < 0 {
            return Err(io::Error::last_os_error());
        }
        // SAFETY: unique new descriptor from memfd_create.
        let f = unsafe { File::from_raw_fd(fd) };
        f.set_len(SIZE as u64)?;
        // SAFETY: seals prohibit truncation for the lifetime of all mappings.
        if unsafe {
            libc::fcntl(
                fd,
                libc::F_ADD_SEALS,
                libc::F_SEAL_GROW | libc::F_SEAL_SHRINK | libc::F_SEAL_SEAL,
            )
        } < 0
        {
            return Err(io::Error::last_os_error());
        }
        Ok(f)
    }
    /// # Safety
    /// The range must stay mapped and accessible with aligned atomic words
    /// until drop. The host seals the file size before sharing the descriptor.
    pub unsafe fn map(f: &File, offset: u64) -> io::Result<Self> {
        // SAFETY: callers supply the sealed file or the guest device range.
        let p = unsafe {
            libc::mmap(
                std::ptr::null_mut(),
                SIZE,
                libc::PROT_READ | libc::PROT_WRITE,
                libc::MAP_SHARED,
                f.as_raw_fd(),
                offset as libc::off_t,
            )
        };
        if p == libc::MAP_FAILED {
            return Err(io::Error::last_os_error());
        }
        Ok(Self(
            NonNull::new(p.cast()).ok_or_else(|| io::Error::other("null mapping"))?,
        ))
    }
    fn word(&self, offset: usize) -> &AtomicU64 {
        assert!(offset < SIZE && offset.is_multiple_of(8));
        // SAFETY: mmap is page-aligned and all concurrent access uses atomic words.
        unsafe { AtomicU64::from_ptr(self.0.as_ptr().add(offset).cast()) }
    }
    fn set(&self, offset: usize, n: u64) {
        self.word(offset).store(n, Release)
    }
    fn get(&self, offset: usize) -> u64 {
        self.word(offset).load(Acquire)
    }
    pub fn init(&self) {
        self.set(8, VERSION);
        self.set(16, SIZE as u64);
        self.set(0, MAGIC);
    }
    pub fn valid(&self) -> bool {
        self.get(0) == MAGIC && self.get(8) == VERSION && self.get(16) == SIZE as u64
    }
    pub fn epoch(&self) -> u64 {
        self.get(EPOCH)
    }
    pub fn state(&self) -> u64 {
        self.get(STATE)
    }
    pub fn ready(&self) {
        self.set(STATE, READY)
    }
    pub fn publish(&self, epoch: u64, seq: u64, task: Task) {
        self.set(JOB, seq);
        self.set(JOB + 8, task as u64);
        self.set(JOB + 16, epoch);
        self.set(EPOCH, epoch);
    }
    pub fn job(&self) -> Option<(u64, u64, Task)> {
        let epoch = self.epoch();
        if !self.valid() || epoch == 0 || self.get(JOB + 16) != epoch {
            return None;
        }
        Some((epoch, self.get(JOB), Task::decode(self.get(JOB + 8))?))
    }
    pub fn begin(&self) -> (u64, u64, Task) {
        let job = self.job().expect("job published before resume");
        self.set(STATE, RUNNING);
        job
    }
    fn slot(seq: u64) -> usize {
        RING + (seq % ((SIZE - RING) / LIMIT) as u64) as usize * LIMIT
    }
    pub fn finish(&self, status: u64, output: &[u8], halfway: impl FnOnce()) {
        let omitted = output.len().saturating_sub(LIMIT);
        let output = &output[omitted..];
        self.finish_tail(status, output, omitted as u64, halfway);
    }
    pub fn finish_tail(&self, status: u64, output: &[u8], omitted: u64, halfway: impl FnOnce()) {
        let (epoch, seq, _) = self.job().expect("current job");
        assert!(output.len() <= LIMIT && (omitted == 0 || output.len() == LIMIT));
        self.set(STATE, WRITING);
        let mut mid = Some(halfway);
        for (i, chunk) in output.chunks(8).enumerate() {
            let mut word = [0; 8];
            word[..chunk.len()].copy_from_slice(chunk);
            self.set(Self::slot(seq) + 8 * i, u64::from_le_bytes(word));
            if i + 1 == output.len().div_ceil(8).div_ceil(2) {
                mid.take().expect("one midpoint")();
            }
        }
        self.set(RECORD + 8, output.len() as u64);
        self.set(RECORD + 16, checksum(epoch, seq, status, omitted, output));
        self.set(RECORD + 24, epoch);
        self.set(RECORD + 32, status);
        self.set(RECORD + 40, omitted);
        self.set(RECORD, seq);
        self.set(STATE, DONE);
    }
    pub fn read(&self, epoch: u64, seq: u64) -> Result<Record, &'static str> {
        if !self.valid()
            || self.epoch() != epoch
            || self.state() != DONE
            || self.get(RECORD) != seq
            || self.get(RECORD + 24) != epoch
        {
            return Err("stale or incomplete");
        }
        let len = self.get(RECORD + 8) as usize;
        let omitted = self.get(RECORD + 40);
        if len > LIMIT || (omitted != 0 && len != LIMIT) {
            return Err("length");
        }
        let status = self.get(RECORD + 32);
        let mut output = Vec::with_capacity(len + 7);
        for i in (0..len).step_by(8) {
            output.extend(self.get(Self::slot(seq) + i).to_le_bytes())
        }
        output.truncate(len);
        if checksum(epoch, seq, status, omitted, &output) != self.get(RECORD + 16) {
            return Err("checksum");
        }
        Ok(Record {
            status,
            output,
            omitted,
        })
    }
}
impl Drop for Book {
    fn drop(&mut self) {
        // SAFETY: this owner unmaps its single mapping exactly once.
        unsafe {
            libc::munmap(self.0.as_ptr().cast(), SIZE);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn independent_mappings_bound_the_ring_and_detect_a_torn_write() {
        let file = Book::new_file().unwrap();
        // SAFETY: both views refer to the same sealed file.
        let (host, guest) = unsafe { (Book::map(&file, 0).unwrap(), Book::map(&file, 0).unwrap()) };
        host.init();
        for seq in 1..=2020 {
            host.publish(seq, seq, Task::Echo);
            guest.begin();
            guest.finish(0, b"hello from a job", || {
                assert!(host.read(seq, seq).is_err())
            });
            assert_eq!(host.read(seq, seq).unwrap().output, b"hello from a job");
        }
        guest.set(RECORD + 8, u64::MAX);
        assert_eq!(host.read(2020, 2020), Err("length"));
    }

    #[test]
    fn result_sizes_and_metadata_are_checked() {
        let file = Book::new_file().unwrap();
        // SAFETY: size-sealed file, mapped for its entire lifetime.
        let book = unsafe { Book::map(&file, 0).unwrap() };
        book.init();
        book.set(8, 1);
        assert!(!book.valid());
        book.init();
        for n in [0, 1, 4096, 4097, 12345, LIMIT, LIMIT + 1, 2 * LIMIT + 17] {
            let bytes: Vec<u8> = (0..n).map(|i| i as u8).collect();
            book.publish(2, 3, Task::Echo);
            book.begin();
            book.finish(0, &bytes, || {});
            let result = book.read(2, 3).unwrap();
            assert_eq!(result.omitted, bytes.len().saturating_sub(LIMIT) as u64);
            assert_eq!(result.output, &bytes[result.omitted as usize..]);
            for offset in [RECORD + 32, RECORD + 40, RECORD + 24, STATE, EPOCH] {
                let old = book.get(offset);
                book.set(offset, old ^ 1);
                let bad = book.read(2, 3).unwrap_err();
                if offset == RECORD + 32 || (offset == RECORD + 40 && n >= LIMIT) {
                    assert_eq!(bad, "checksum");
                }
                book.set(offset, old);
            }
        }
    }

    /// The guest can write any word of this memory at any time. Whatever it
    /// leaves there, the host must neither panic nor return more than the
    /// limit. This does not stop a guest that computes a right checksum.
    #[test]
    fn a_hostile_guest_cannot_panic_the_host() {
        let file = Book::new_file().unwrap();
        // SAFETY: size-sealed file, mapped for its entire lifetime.
        let book = unsafe { Book::map(&file, 0).unwrap() };
        let mut seed = 0x9e37_79b9_7f4a_7c15u64;
        let mut next = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        };
        let near = |n: u64, r: u64| match r % 6 {
            0 => 0,
            1 => u64::MAX - n % 9,
            2 => LIMIT as u64 - 4 + n % 9,
            3 => (2 * LIMIT) as u64 - 4 + n % 9,
            4 => n % 64,
            _ => n,
        };
        let words: Vec<usize> = (0..320)
            .step_by(8)
            .chain((JOB..JOB + 64).step_by(8))
            .collect();
        for round in 0..1_500u64 {
            book.init();
            book.publish(round + 1, round + 1, Task::Command);
            // Look like a finished job, then damage a few header words.
            book.set(STATE, DONE);
            book.set(RECORD, round + 1);
            book.set(RECORD + 24, round + 1);
            book.set(256, round + 1);
            book.set(264, round + 1);
            for _ in 0..next() % 6 {
                let at = words[(next() % words.len() as u64) as usize];
                let value = near(next(), next());
                book.set(at, value);
            }
            // CRC32 is no signature. Only a random record is refused here.
            assert!(book.read(round + 1, round + 1).is_err());
            let (tail, _) = book.incomplete(round + 1, round + 1);
            assert!(tail.len() <= LIMIT);
            let _ = book.read_command(round + 1, round + 1);
            let _ = book.job();
        }
    }
}
