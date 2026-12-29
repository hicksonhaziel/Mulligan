//! The host owns deadlines and the job queue. The peer sends one event
//! per parked boundary and must wait for the deadline reply before resuming.
mod commands;
mod remote;
use mulligan_notebook::{Book, DONE, READY, Task, WRITING};
use std::io::{Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::net::UnixStream;
use std::os::unix::process::CommandExt;
use std::process::Command;
use std::time::Duration;

#[derive(PartialEq, Eq, Debug, Clone, Copy)]
enum Verdict {
    Passed,
    Failed,
    Crashed,
    Timeout,
    Invalid,
}

fn verdict(book: &Book, seq: u64, event: u8, task: Task) -> Verdict {
    match event {
        b'F' => Verdict::Crashed,
        b'T' => Verdict::Timeout,
        b'B' => match book.read(seq, seq) {
            Ok(record) if record.status != 0 => Verdict::Failed,
            Ok(record) => {
                let right = match task {
                    Task::Empty => record.output.is_empty() && record.omitted == 0,
                    Task::Long => {
                        record.output == [b'x'; mulligan_notebook::LIMIT] && record.omitted == 6
                    }
                    _ => {
                        record.output == format!("result for job {seq:08}\n").as_bytes()
                            && record.omitted == 0
                    }
                };
                if right {
                    Verdict::Passed
                } else {
                    Verdict::Crashed
                }
            }
            _ => Verdict::Crashed,
        },
        _ => Verdict::Invalid,
    }
}

struct Queue {
    epoch: u64,
    parked: bool,
}
impl Queue {
    fn publish(&mut self, book: &Book, task: Task) -> u64 {
        assert!(self.parked, "publication after resume");
        self.epoch += 1;
        book.publish(self.epoch, self.epoch, task);
        self.epoch
    }
    fn resume(&mut self, book: &Book, task: Task) -> Result<(), &'static str> {
        if !self.parked || book.job() != Some((self.epoch, self.epoch, task)) {
            return Err("missing or stale job");
        }
        self.parked = false;
        Ok(())
    }
    fn park(&mut self, book: &Book, seq: u64) -> Result<(), &'static str> {
        if self.parked || self.epoch != seq || book.epoch() != seq || !book.valid() {
            return Err("missing rewind or lost notebook");
        }
        self.parked = true;
        Ok(())
    }
}
fn run(book: &Book, mut stream: UnixStream, offline: bool, rounds: usize) {
    stream
        .set_read_timeout(Some(Duration::from_secs(180)))
        .unwrap();
    stream
        .set_write_timeout(Some(Duration::from_secs(10)))
        .unwrap();
    let mut signal = [0; 1];
    stream.read_exact(&mut signal).expect("mark bell");
    assert_eq!(signal, [b'M']);
    assert_eq!((book.state(), book.epoch()), (READY, 0));
    let mut queue = Queue {
        epoch: 0,
        parked: true,
    };
    let mut jobs = vec![Task::Echo; rounds];
    if !offline {
        jobs.extend([Task::Panic, Task::Echo])
    }
    jobs.extend([Task::Kill, Task::Echo, Task::Silent, Task::Echo]);
    if offline {
        jobs.extend([Task::Double, Task::Echo])
    }
    jobs.extend([Task::Fail, Task::Empty, Task::Long, Task::BadBell]);
    let curve = std::env::var_os("MULLIGAN_CURVE").is_some();
    for task in jobs {
        let seq = queue.publish(book, task);
        queue.resume(book, task).unwrap();
        let ms: u32 = match task {
            Task::Kill | Task::Silent => {
                if offline {
                    100
                } else {
                    3000
                }
            }
            _ => {
                if offline {
                    5000
                } else if curve {
                    120000
                } else {
                    30000
                }
            }
        };
        stream.write_all(&ms.to_le_bytes()).unwrap();
        stream.read_exact(&mut signal).expect("parked boundary");
        queue.park(book, seq).unwrap();
        let result = verdict(book, seq, signal[0], task);
        let expected = match task {
            Task::Echo | Task::Empty | Task::Long => Verdict::Passed,
            Task::Fail => Verdict::Failed,
            Task::Panic => Verdict::Crashed,
            Task::Kill | Task::Silent => Verdict::Timeout,
            Task::Double | Task::BadBell => Verdict::Invalid,
            Task::Command | Task::Stop => unreachable!(),
        };
        println!(
            "RESULT seq={seq} epoch={} task={task:?} event={} state={} verdict={result:?}",
            book.epoch(),
            char::from(signal[0]),
            book.state()
        );
        assert_eq!(result, expected, "job {seq}");
        // A separate oracle checks the exact data of the lab fixtures.
        if matches!(result, Verdict::Passed | Verdict::Failed) {
            let record = book.read(seq, seq).unwrap();
            assert_eq!(record.status, u64::from(task == Task::Fail));
            if task == Task::Fail {
                assert_eq!(
                    record.output,
                    format!("result for job {seq:08}\n").as_bytes()
                );
            }
            if task != Task::Echo {
                println!(
                    "OUTPUT seq={seq} status={} kept={} omitted={}",
                    record.status,
                    record.output.len(),
                    record.omitted
                );
            }
        }
        match task {
            Task::Kill => assert_eq!(book.state(), WRITING),
            Task::Silent => {
                assert_eq!(book.state(), DONE);
                book.read(seq, seq).unwrap();
            }
            Task::BadBell => assert_eq!(signal[0], b'I'),
            Task::Double => assert_eq!(signal[0], b'D'),
            _ => {}
        }
    }
    println!(
        "JOBS ordinary={rounds} records={} offline={offline}",
        queue.epoch
    );
    queue.publish(book, Task::Stop);
    queue.resume(book, Task::Stop).unwrap();
    stream.write_all(&0u32.to_le_bytes()).unwrap();
}

fn launch(program: &str, offline: bool) -> (Book, UnixStream, std::process::Child) {
    let file = Book::new_file().unwrap();
    // SAFETY: the new file has the exact size and immutable size seals.
    let book = unsafe { Book::map(&file, 0).unwrap() };
    book.init();
    let (host, peer) = UnixStream::pair().unwrap();
    let fds = [file.as_raw_fd(), peer.as_raw_fd()];
    let mut command = Command::new(program);
    command
        .env("MULLIGAN_BOOK", fds[0].to_string())
        .env("MULLIGAN_CONTROL", fds[1].to_string());
    if offline {
        command.arg("offline");
    } else {
        command.env("VIRTAX_TRY_CASE", "notebook").args([
            "--ignored",
            "--nocapture",
            "--test-threads=1",
            "--exact",
            "the_same_process_returns_to_its_mark",
        ]);
    }
    // SAFETY: only async-signal-safe syscalls in the post-fork child. Avoid
    // clearing CLOEXEC on the parent's copy or inheriting unrelated files.
    unsafe {
        command.pre_exec(move || {
            for fd in fds {
                if libc::fcntl(fd, libc::F_SETFD, 0) < 0 {
                    return Err(std::io::Error::last_os_error());
                }
            }
            Ok(())
        });
    }
    let process = command.spawn().expect("start peer");
    drop(peer);
    (book, host, process)
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    if args.get(1).is_some_and(|s| s == "run") {
        std::process::exit(match commands::run(&args[2..]) {
            Ok(true) => 0,
            Ok(false) => 1,
            Err(e) => {
                eprintln!("{e}");
                2
            }
        });
    }
    assert!(
        matches!(args.get(1).map(String::as_str), Some("offline" | "lab")),
        "offline AGENT or lab REWIND_LAB"
    );
    let offline = args[1] == "offline";
    let (book, host, mut process) = launch(&args[2], offline);
    let rounds = std::env::var("MULLIGAN_ROUNDS").map_or(1000, |v| v.parse().unwrap());
    run(&book, host, offline, rounds);
    assert!(process.wait().unwrap().success(), "peer failed");
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::FileExt;
    fn fixture() -> (std::fs::File, Book, Queue) {
        let f = Book::new_file().unwrap();
        // SAFETY: size-sealed local file.
        let b = unsafe { Book::map(&f, 0).unwrap() };
        b.init();
        let mut q = Queue {
            epoch: 0,
            parked: true,
        };
        q.publish(&b, Task::Echo);
        q.resume(&b, Task::Echo).unwrap();
        b.begin();
        b.finish(0, b"result for job 00000001\n", || {});
        assert_eq!(verdict(&b, 1, b'B', Task::Echo), Verdict::Passed);
        (f, b, q)
    }
    #[test]
    fn old_sequence() {
        let (f, b, _) = fixture();
        f.write_all_at(&0u64.to_le_bytes(), 192).unwrap();
        assert_eq!(verdict(&b, 1, b'B', Task::Echo), Verdict::Crashed);
    }
    #[test]
    fn bad_checksum() {
        let (f, b, _) = fixture();
        f.write_all_at(&u64::MAX.to_le_bytes(), 208).unwrap();
        assert_eq!(verdict(&b, 1, b'B', Task::Echo), Verdict::Crashed);
    }
    #[test]
    fn epoch_not_raised() {
        let (_, b, mut q) = fixture();
        q.park(&b, 1).unwrap();
        q.publish(&b, Task::Echo);
        b.publish(1, 2, Task::Echo);
        assert!(q.resume(&b, Task::Echo).is_err());
    }
    #[test]
    #[should_panic(expected = "publication after resume")]
    fn late_publication() {
        let (_, b, mut q) = fixture();
        q.publish(&b, Task::Echo);
    }
    #[test]
    fn notebook_rolled_back() {
        let (_, _, mut q) = fixture();
        let (_, blank, _) = fixture();
        blank.publish(0, 0, Task::Echo);
        assert!(q.park(&blank, 1).is_err());
    }
    #[test]
    fn lost_bell() {
        let (_, b, _) = fixture();
        assert_eq!(verdict(&b, 1, b'T', Task::Echo), Verdict::Timeout);
    }
    #[test]
    fn duplicate_bell() {
        let (_, b, _) = fixture();
        assert_eq!(verdict(&b, 1, b'D', Task::Echo), Verdict::Invalid);
    }
    #[test]
    fn fall_overrides_valid_record() {
        let (_, b, _) = fixture();
        assert_eq!(verdict(&b, 1, b'F', Task::Echo), Verdict::Crashed);
    }
    #[test]
    #[should_panic(expected = "publication after resume")]
    fn timeout_without_rewind() {
        let (_, b, mut q) = fixture();
        assert_eq!(verdict(&b, 1, b'T', Task::Echo), Verdict::Timeout);
        q.publish(&b, Task::Echo);
    }

    #[test]
    fn right_text_with_nonzero_exit_is_failed() {
        let (_, b, _) = fixture();
        b.begin();
        b.finish(1, b"result for job 00000001\n", || {});
        assert_eq!(verdict(&b, 1, b'B', Task::Echo), Verdict::Failed);
    }

    #[test]
    fn wrong_text_never_passes() {
        let (_, b, _) = fixture();
        b.begin();
        b.finish(0, b"wrong", || {});
        assert_eq!(verdict(&b, 1, b'B', Task::Echo), Verdict::Crashed);
    }
}
