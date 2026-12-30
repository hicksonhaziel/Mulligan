//! The guest supervisor stays PID 1 so the marked agent can be killed.
mod command;
mod paired;
use mulligan_notebook::{ADDRESS, BELL, Book, Task};
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::os::fd::{AsRawFd, FromRawFd};
use std::os::unix::net::UnixStream;
use std::os::unix::process::ExitStatusExt;
use std::process::Command;
use std::time::{Duration, Instant};

fn hang() -> ! {
    loop {
        std::thread::park()
    }
}
fn ring(byte: u8) {
    // SAFETY: ioperm succeeded for this port on this thread. The compiler
    // must complete the preceding notebook stores before the I/O exit.
    unsafe {
        std::arch::asm!("out dx, al",in("dx") BELL,in("al") byte,options(nostack,preserves_flags));
    }
}
fn child(seq: u64, task: Task) {
    if task == Task::Panic {
        // Only the disposable guest supervisor launches this command.
        let cmd = fs::read_to_string("/proc/cmdline").unwrap();
        assert!(
            cmd.split_whitespace()
                .any(|x| x == "mulligan.disposable=phase4")
        );
        assert_eq!(
            fs::read_to_string("/.mulligan-lab").unwrap(),
            "notebook-v1\n"
        );
        fs::write("/proc/sysrq-trigger", b"c").expect("guest SysRq");
        panic!("guest panic returned");
    }
    match task {
        Task::Empty => return,
        Task::Long => print!("prefix{}", "x".repeat(mulligan_notebook::LIMIT)),
        _ => println!("result for job {seq:08}"),
    }
    if task == Task::Fail {
        std::io::stdout().flush().unwrap();
        std::process::exit(1);
    }
}

fn execute(book: &Book, offline: bool, mut notify: impl FnMut(u8)) {
    let (epoch, seq, task) = book.begin();
    if task == Task::Command {
        let Some(job) = book.read_command(epoch, seq) else {
            notify(b'I');
            return;
        };
        book.start_output(epoch, seq);
        let (status, bytes, omitted) =
            command::execute(job, |chunk| book.append_output(seq, chunk));
        book.finish_tail(status, &bytes, omitted, || {});
        notify(b'B');
        return;
    }
    if task == Task::Stop {
        return;
    }
    assert!(!offline || task != Task::Panic);
    let path = if offline {
        std::env::current_exe().unwrap()
    } else {
        "/init".into()
    };
    let result = Command::new(path)
        .arg("child")
        .arg(seq.to_string())
        .arg((task as u64).to_string())
        .output()
        .expect("start job");
    let mut bytes = result.stdout;
    bytes.extend(result.stderr);
    book.finish(result.status.code().unwrap_or(255) as u64, &bytes, || {
        if task == Task::Kill {
            // SAFETY: SIGKILL targets only this disposable agent process.
            unsafe {
                libc::raise(libc::SIGKILL);
            }
            unreachable!()
        }
    });
    if task == Task::BadBell {
        notify(b'F');
    } else if task != Task::Silent {
        notify(b'B')
    }
    if task == Task::Double {
        notify(b'B')
    }
}

fn offline() {
    let fd = |k| std::env::var(k).unwrap().parse().unwrap();
    // SAFETY: the launcher passes two distinct owned descriptors and seals
    // the memfd size. The channel has one writer on each side.
    let (file, mut control) = unsafe {
        (
            File::from_raw_fd(fd("MULLIGAN_BOOK")),
            UnixStream::from_raw_fd(fd("MULLIGAN_CONTROL")),
        )
    };
    for fd in [file.as_raw_fd(), control.as_raw_fd()] {
        assert_eq!(
            // SAFETY: the peer owns these two live descriptors until exit.
            unsafe { libc::fcntl(fd, libc::F_SETFD, libc::FD_CLOEXEC) },
            0
        );
    }
    control
        .set_read_timeout(Some(Duration::from_secs(60)))
        .unwrap();
    // SAFETY: sealed by the parent.
    let book = unsafe { Book::map(&file, 0).unwrap() };
    book.ready();
    let seen = book.epoch();
    let mut event = b'M';
    loop {
        control.write_all(&[event]).unwrap();
        let mut buf = [0; 4];
        control.read_exact(&mut buf).unwrap();
        let ms = u32::from_le_bytes(buf);
        if ms == 0 {
            break;
        }
        let (mut rx, mut tx) = UnixStream::pair().unwrap();
        rx.set_read_timeout(Some(Duration::from_millis(ms.into())))
            .unwrap();
        // SAFETY: this process is single-threaded. The child exits without
        // unwinding or returning to the parent's control loop.
        let pid = unsafe { libc::fork() };
        assert!(pid >= 0);
        if pid == 0 {
            // SAFETY: only the offline child and its descendants join this group.
            assert_eq!(unsafe { libc::setpgid(0, 0) }, 0);
            drop(rx);
            assert_ne!(book.epoch(), seen);
            execute(&book, true, |byte| tx.write_all(&[byte]).unwrap());
            // SAFETY: exit just the fork.
            unsafe { libc::_exit(0) }
        }
        let mut bell = [0; 1];
        // Hold the parent's tx open during this bounded wait so that a
        // missing bell actually expires, even when SIGKILL closes the child.
        let got = rx.read(&mut bell);
        drop(tx);
        // A live return would discard background children too. Wait for
        // a successful agent before removing the rest of its group.
        if got.is_err() {
            // SAFETY: the unreaped child still owns this process ID.
            unsafe {
                libc::kill(-pid, libc::SIGKILL);
                libc::kill(pid, libc::SIGKILL);
            }
        } else {
            // SAFETY: WNOWAIT pins the group leader until waitpid below.
            unsafe {
                let mut info = std::mem::zeroed();
                assert_eq!(
                    libc::waitid(
                        libc::P_PID,
                        pid as _,
                        &mut info,
                        libc::WEXITED | libc::WNOWAIT
                    ),
                    0
                );
                libc::kill(-pid, libc::SIGKILL);
            }
        }
        let mut status = 0;
        // SAFETY: only this process waits on this child.
        assert_eq!(unsafe { libc::waitpid(pid, &mut status, 0) }, pid);
        let mut extra = Vec::new();
        rx.read_to_end(&mut extra).unwrap();
        event = match got {
            Ok(1) if !extra.is_empty() => b'D',
            Ok(1) if status == 0 && bell[0] == b'B' => b'B',
            Ok(1) if status == 0 => b'I',
            Err(e)
                if matches!(
                    e.kind(),
                    std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut
                ) =>
            {
                b'T'
            }
            _ => b'F',
        };
        if libc::WIFSIGNALED(status) {
            // Standard output belongs to the replies that the host prints.
            eprintln!("AGENT signal={}", libc::WTERMSIG(status));
        }
    }
}

fn settle(quiet: bool) {
    let end = Instant::now() + Duration::from_secs(30);
    loop {
        // SAFETY: called inside the private guest before its mark.
        unsafe {
            libc::sync();
        }
        let dirty = fs::read_to_string("/proc/meminfo")
            .unwrap()
            .lines()
            .filter(|l| l.starts_with("Dirty:") || l.starts_with("Writeback:"))
            .map(|l| l.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap())
            .sum::<u64>();
        let stat = fs::read_to_string("/proc/stat").unwrap();
        let run = stat
            .lines()
            .find_map(|l| l.strip_prefix("procs_running "))
            .unwrap()
            .parse::<u32>()
            .unwrap();
        if dirty == 0 && run <= 1 {
            if !quiet {
                println!("SETTLED dirty_kib={dirty} running={run}");
            }
            return;
        }
        assert!(Instant::now() < end, "guest did not settle");
        std::thread::sleep(Duration::from_millis(10));
    }
}

fn guest(service: bool) {
    let cmd = fs::read_to_string("/proc/cmdline").unwrap();
    if service {
        assert!(
            cmd.split_whitespace().any(|s| s == "mulligan.commands=3"),
            "start with the commands profile"
        );
    } else {
        assert!(
            cmd.split_whitespace()
                .any(|s| s == "mulligan.disposable=phase4")
        );
        assert_eq!(
            fs::read_to_string("/.mulligan-lab").unwrap(),
            "notebook-v1\n"
        );
    }
    let dry = cmd
        .split_whitespace()
        .find_map(|s| s.strip_prefix("mulligan.dry="))
        .map(|v| Task::decode(v.parse().unwrap()).unwrap());
    let qemu = service && cmd.split_whitespace().any(|s| s == "mulligan.qemu=1");
    assert!(!service || dry.is_none());
    let address = if dry.is_some() || qemu {
        // Plain QEMU assigns the shared-memory BAR. Its address is firmware-specific.
        let pci = fs::read_dir("/sys/bus/pci/devices")
            .unwrap()
            .flatten()
            .map(|e| e.path())
            .find(|p| fs::read_to_string(p.join("device")).unwrap().trim() == "0x1110")
            .expect("QEMU shared memory");
        let resources = fs::read_to_string(pci.join("resource")).unwrap();
        let bar = resources
            .lines()
            .nth(2)
            .unwrap()
            .split_whitespace()
            .next()
            .unwrap();
        u64::from_str_radix(bar.trim_start_matches("0x"), 16).unwrap()
    } else {
        ADDRESS
    };
    assert!(address >= 0xc0000000);
    let f = OpenOptions::new()
        .read(true)
        .write(true)
        .open("/dev/mem")
        .unwrap();
    // SAFETY: only the disposable launcher installs the external 4 MiB range.
    let book = unsafe { Book::map(&f, address).unwrap() };
    if dry.is_some() {
        book.init()
    }
    if service {
        let until = Instant::now() + Duration::from_secs(180);
        while !book.valid() {
            assert!(
                Instant::now() < until,
                "controller did not initialize a version 3 notebook"
            );
            std::thread::sleep(Duration::from_millis(10));
        }
    }
    assert!(book.valid(), "notebook signature");
    // SAFETY: enable only the single reserved guest port, never inherited by a job.
    assert_eq!(unsafe { libc::ioperm(BELL.into(), 1, 1) }, 0);
    // The curve uses a pre-touched working set, so every run dirties
    // the requested pages rather than allocating them after the mark.
    let curve = cmd.split_whitespace().any(|a| a == "mulligan.curve=1");
    let mut working = if curve {
        vec![0x31u8; 100_000 * 4096]
    } else {
        Vec::new()
    };
    settle(service);
    let paired = cmd
        .split_whitespace()
        .any(|a| a == "mulligan.paired=1")
        .then(paired::Pair::prepare);
    let seen = book.epoch();
    assert_eq!(seen, 0);
    book.ready();
    if !service {
        println!("AGENT ready gpa={address:#x} seen={seen}");
        // Pending tty bytes belong to guest RAM and would be emitted again
        // on every return. Drain the boot messages before asking for the mark.
        std::io::stdout().flush().unwrap();
        // SAFETY: fd 1 is the guest console inherited from PID 1.
        assert_eq!(unsafe { libc::tcdrain(1) }, 0);
    }
    ring(b'M');
    if let Some(t) = dry {
        let seq = cmd
            .split_whitespace()
            .find_map(|a| a.strip_prefix("mulligan.seq="))
            .map_or(1, |n| n.parse().unwrap());
        if t == Task::Command {
            book.command(
                1,
                seq,
                &mulligan_notebook::Job {
                    directory: "/tmp".into(),
                    argv: vec![
                        "/init".into(),
                        "child".into(),
                        seq.to_string().into(),
                        "1".into(),
                    ],
                },
            )
            .unwrap()
        } else {
            book.publish(1, seq, t)
        }
    }
    while book.epoch() == seen {
        std::hint::spin_loop();
    }
    if let Some(pair) = paired.as_ref() {
        pair.returned();
    }
    // SAFETY: revoke the port before starting the job process.
    assert_eq!(unsafe { libc::ioperm(BELL.into(), 1, 0) }, 0);
    if curve {
        let (_, seq, _) = book.job().expect("curve job");
        let count = match seq {
            1..=20 => 0,
            21..=40 => 100,
            41..=60 => 1000,
            61..=80 => 10_000,
            81..=85 => 100_000,
            _ => 0,
        };
        for byte in working.iter_mut().step_by(4096).take(count) {
            // SAFETY: a distinct live byte each time. Keep the writes observable
            // even though the job will discard its address space.
            unsafe {
                assert_eq!(std::ptr::read_volatile(byte), 0x31);
                std::ptr::write_volatile(byte, 0x73);
            }
        }
        println!("TOUCHED seq={seq} pages={count}");
        std::io::stdout().flush().unwrap();
        // SAFETY: inherited guest console.
        assert_eq!(unsafe { libc::tcdrain(1) }, 0);
    }
    if service {
        match book.job().expect("published command").2 {
            Task::Stop if std::env::var_os("MULLIGAN_SESSION").is_some() => return,
            Task::Stop => hang(),
            Task::Command => {}
            _ => panic!("expected command or stop"),
        }
    }
    execute(&book, false, |b| {
        // SAFETY: the child has already exited, and the monitor owns this port.
        assert_eq!(unsafe { libc::ioperm(BELL.into(), 1, 1) }, 0);
        ring(b);
    });
    if qemu {
        let (epoch, seq, _) = book.job().unwrap();
        let result = book.read(epoch, seq).unwrap();
        println!(
            "QEMU command seq={seq} status={} omitted={} output={}",
            result.status,
            result.omitted,
            String::from_utf8_lossy(&result.output)
        );
    }
    if dry == Some(Task::Stop) {
        println!("DRY stopped");
        hang();
    }
    if let Some(task) = dry {
        let (_, seq, _) = book.job().unwrap();
        let record = book.read(1, seq).unwrap();
        assert_eq!(record.status, u64::from(task == Task::Fail));
        assert_eq!(record.omitted, if task == Task::Long { 6 } else { 0 });
        match task {
            Task::Empty => assert!(record.output.is_empty()),
            Task::Long => assert_eq!(record.output, vec![b'x'; mulligan_notebook::LIMIT]),
            _ => assert_eq!(
                record.output,
                format!("result for job {seq:08}\n").as_bytes()
            ),
        }
        println!("DRY record=ok task={task:?}");
    }
    hang()
}

fn init() -> ! {
    assert_eq!(std::process::id(), 1);
    for (kind, at) in [(c"proc", c"/proc"), (c"sysfs", c"/sys")] {
        assert_eq!(
            // SAFETY: constant C strings and no mount options.
            unsafe {
                libc::mount(
                    kind.as_ptr(),
                    at.as_ptr(),
                    kind.as_ptr(),
                    0,
                    std::ptr::null(),
                )
            },
            0
        );
    }
    if !std::path::Path::new("/dev/mem").exists() {
        assert_eq!(
            // SAFETY: private guest devtmpfs mount with no options.
            unsafe {
                libc::mount(
                    c"devtmpfs".as_ptr(),
                    c"/dev".as_ptr(),
                    c"devtmpfs".as_ptr(),
                    0,
                    std::ptr::null(),
                )
            },
            0
        );
    }
    let service = fs::read_to_string("/proc/cmdline")
        .unwrap()
        .split_whitespace()
        .any(|s| s == "mulligan.commands=3");
    let status = Command::new("/init")
        .arg(if service { "serve" } else { "guest" })
        .status()
        .unwrap();
    println!("AGENT exit={status} signal={:?}", status.signal());
    hang()
}
fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(String::as_str) {
        Some("offline") => offline(),
        Some("child") => child(
            a[2].parse().unwrap(),
            Task::decode(a[3].parse().unwrap()).unwrap(),
        ),
        Some("guest") => guest(false),
        Some("serve") => guest(true),
        Some("request") if a.len() == 4 => {
            // A single request belongs to this boot of the command.
            // The session listener is already present in the mark.
            let mut peer = UnixStream::connect(&a[2]).expect("connect to session");
            peer.write_all(a[3].as_bytes()).unwrap();
            peer.shutdown(std::net::Shutdown::Write).unwrap();
            let count = std::io::copy(&mut peer, &mut std::io::stdout()).unwrap();
            assert!(count > 0, "missing session reply");
        }
        None => init(),
        _ => panic!("unknown mode"),
    }
}
