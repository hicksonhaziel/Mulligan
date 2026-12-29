//! Single-machine command queue. The peer only asks for work at a boundary.
use super::{Book, Queue, Task};
use mulligan_notebook::{Job, READY};
use std::error::Error;
use std::fs::{self, File};
use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::sync::mpsc;
use std::time::{Duration, Instant};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn xml(bytes: &[u8]) -> String {
    let mut text = String::new();
    for c in String::from_utf8_lossy(bytes).chars() {
        match c {
            '<' => text.push_str("&lt;"),
            '>' => text.push_str("&gt;"),
            '&' => text.push_str("&amp;"),
            '"' => text.push_str("&quot;"),
            '\'' => text.push_str("&apos;"),
            '\t' | '\n' | '\r' => text.push(c),
            '\0'..='\u{1f}' | '\u{fffe}' | '\u{ffff}' => text.push('\u{fffd}'),
            _ => text.push(c),
        }
    }
    text
}

fn describe(code: u64) -> String {
    match code {
        0 => "pass".into(),
        1..=255 => format!("exit-{code}"),
        257..=383 => format!("signal-{}", code - 256),
        512..=4607 => format!("io-{}", code - 512),
        _ => "invalid-status".into(),
    }
}

struct Reply {
    seq: u64,
    name: String,
    outcome: String,
    partial: &'static str,
    output: Vec<u8>,
    omitted: u64,
    elapsed: Duration,
}

fn report(
    mut file: Option<File>,
    count: Option<usize>,
    replies: mpsc::Receiver<Reply>,
) -> std::io::Result<()> {
    if let (Some(file), Some(count)) = (&mut file, count) {
        writeln!(
            file,
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<testsuite name=\"mulligan\" tests=\"{}\">",
            count
        )?;
    }
    for Reply {
        seq,
        name,
        outcome,
        partial,
        output,
        omitted,
        elapsed,
    } in replies
    {
        if count.is_none() {
            let mut out = std::io::stdout().lock();
            writeln!(
                out,
                "{seq} {outcome} {omitted} {} {}",
                output.len(),
                elapsed.as_micros()
            )?;
            out.write_all(&output)?;
            out.flush()?;
            continue;
        }
        writeln!(
            std::io::stdout(),
            "job={seq} test={name:?} result={outcome}{partial} kept={} omitted={omitted} elapsed_us={}",
            output.len(),
            elapsed.as_micros()
        )?;
        if let Some(file) = &mut file {
            writeln!(
                file,
                "<testcase classname=\"command\" name=\"{}\" time=\"{:.6}\">",
                xml(name.as_bytes()),
                elapsed.as_secs_f64()
            )?;
            if outcome != "pass" {
                writeln!(file, "<failure message=\"{outcome}\"/>")?;
            }
            if !partial.is_empty() || omitted > 0 {
                let note = if partial.is_empty() {
                    ""
                } else {
                    "incomplete output, "
                };
                writeln!(
                    file,
                    "<system-err>{note}{omitted} leading bytes omitted</system-err>"
                )?;
            }
            writeln!(file, "<system-out>{}</system-out></testcase>", xml(&output))?;
        } else {
            std::io::stdout().write_all(&output)?;
        }
    }
    if let Some(file) = &mut file {
        writeln!(file, "</testsuite>")?;
    }
    Ok(())
}

struct Batch<'a> {
    tests: Option<Vec<String>>,
    argv: &'a [String],
    dir: &'a str,
    timeout: u32,
    report: Option<File>,
}
impl Batch<'_> {
    fn job(&self, name: &str) -> Job {
        Job {
            directory: self.dir.into(),
            argv: self
                .argv
                .iter()
                .map(|s| s.replace("{test}", name).into())
                .collect(),
        }
    }

    fn dispatch(mut self, book: Book, stream: UnixStream, remote: bool) -> Result<bool> {
        // Even a blocked pipe must not hold the VMM lock. At worst this
        // queues one bounded output record per job in the supplied batch.
        let (send, replies) = mpsc::channel();
        let file = self.report.take();
        let count = self.tests.as_ref().map(Vec::len);
        std::thread::scope(|scope| {
            let writer = scope.spawn(move || report(file, count, replies));
            let result = self.drive(book, stream, send, remote);
            writer.join().map_err(|_| "report thread panicked")??;
            result
        })
    }

    fn drive(
        &self,
        book: Book,
        mut stream: UnixStream,
        send: mpsc::Sender<Reply>,
        remote: bool,
    ) -> Result<bool> {
        let mut event = [0];
        stream.set_read_timeout(Some(Duration::from_secs(180)))?;
        stream.set_write_timeout(Some(Duration::from_secs(10)))?;
        stream.read_exact(&mut event)?;
        if event != *b"M" || (book.state(), book.epoch()) != (READY, 0) {
            return Err("missing fresh mark".into());
        }
        let mut queue = Queue {
            epoch: 0,
            parked: true,
        };
        let mut passed = true;
        let limit = Duration::from_millis(self.timeout.into()) + Duration::from_secs(120);
        stream.set_read_timeout(Some(limit))?;
        // A finite batch never reads stdin. For adaptive trials the next
        // line depends on the preceding verdict. The VMM bounds idle time.
        let orders: Box<dyn Iterator<Item = std::io::Result<String>> + '_> = match &self.tests {
            Some(names) => Box::new(names.iter().cloned().map(Ok)),
            None => Box::new(std::io::stdin().lines()),
        };
        for name in orders {
            let name = name?;
            if name.is_empty() {
                return Err("empty trial".into());
            }
            let start = Instant::now();
            let seq = queue.epoch + 1;
            book.command(seq, seq, &self.job(&name))?;
            queue.epoch = seq;
            queue.resume(&book, Task::Command)?;
            stream.write_all(&self.timeout.to_le_bytes())?;
            stream.read_exact(&mut event)?;
            queue.park(&book, seq)?;
            let (outcome, output, omitted) = match event[0] {
                b'S' if remote => break,
                b'B' => {
                    let record = book.read(seq, seq)?;
                    (describe(record.status), record.output, record.omitted)
                }
                b'T' | b'F' => {
                    let (output, omitted) = book.incomplete(seq, seq);
                    let outcome = if event[0] == b'T' { "timeout" } else { "crash" };
                    (outcome.into(), output, omitted)
                }
                _ => return Err("invalid boundary".into()),
            };
            let elapsed = start.elapsed();
            let partial = if matches!(event[0], b'T' | b'F') {
                " incomplete"
            } else {
                ""
            };
            passed &= outcome == "pass";
            // A writer error is returned on join. Finish the protocol either way.
            let _ = send.send(Reply {
                seq,
                name,
                outcome,
                partial,
                output,
                omitted,
                elapsed,
            });
        }
        queue.publish(&book, Task::Stop);
        queue.resume(&book, Task::Stop)?;
        stream.write_all(&0u32.to_le_bytes())?;
        if remote {
            let mut end = [0];
            stream.read_exact(&mut end)?;
            if &end != b"U" {
                return Err("missing unmark".into());
            }
            if &event == b"S" {
                return Err("scratch page limit reached".into());
            }
        }
        Ok(passed)
    }
}

pub fn run(args: &[String]) -> Result<bool> {
    let sep = args
        .iter()
        .position(|a| a == "--")
        .ok_or("run --offline AGENT -- PROGRAM [ARG...]")?;
    let mut options = args[..sep].iter();
    let mut agent = None;
    let mut remote = None;
    let mut period = 0u64;
    let mut dir = "/";
    let mut timeout = 60u32;
    let mut report = None;
    let argv = &args[sep + 1..];
    let mut tests = None;
    let mut adaptive = false;
    while let Some(key) = options.next() {
        let value = options.next().ok_or("option requires a value")?;
        match key.as_str() {
            "--offline" => agent = Some(value),
            "--socket" => remote = Some(value),
            "--prove" => {
                period = value.parse()?;
                if period == 0 {
                    return Err("proof period must be positive".into());
                }
            }
            "--dir" => dir = value,
            "--each" if adaptive || tests.is_some() => return Err("duplicate --each".into()),
            "--each" if value == "-" => adaptive = true,
            "--each" => {
                tests = Some(
                    fs::read_to_string(value)?
                        .lines()
                        .map(String::from)
                        .collect::<Vec<_>>(),
                )
            }
            "--report" => report = Some(value),
            "--timeout" => timeout = value.parse()?,
            _ => return Err(format!("unknown option {key}").into()),
        }
    }
    if argv.is_empty() || !(1..=3600).contains(&timeout) {
        return Err("expected a command and timeout of 1..3600 seconds".into());
    }
    let tests = tests.unwrap_or_else(|| vec![argv[0].clone()]);
    if tests.is_empty() || tests.iter().any(|s| s.is_empty()) {
        return Err("empty test name or list".into());
    }
    if adaptive && report.is_some() {
        return Err("use --report with a finite test list".into());
    }
    let mut batch = Batch {
        tests: (!adaptive).then_some(tests),
        argv,
        dir,
        timeout: timeout * 1000,
        report: None,
    };
    for name in batch.tests.iter().flatten() {
        batch.job(name).encode()?;
    }
    if agent.is_some() == remote.is_some() || (agent.is_some() && period != 0) {
        return Err("use one of --socket PATH [--prove N] or --offline AGENT".into());
    }
    batch.report = report.map(File::create).transpose()?;
    if let Some(path) = remote {
        let (stream, _lock, book) = crate::remote::connect(path, period)?;
        return batch.dispatch(book, stream, true);
    }
    let path = agent.ok_or("missing offline agent")?;
    let (book, stream, mut peer) = super::launch(path, true);
    let result = batch.dispatch(book, stream, false);
    let status = peer.wait()?;
    let passed = result?;
    if !status.success() {
        return Err("peer failed".into());
    }
    Ok(passed)
}

#[cfg(test)]
mod lab {
    use super::*;
    use std::os::fd::AsRawFd;

    #[test]
    #[ignore = "requires two disposable forks waiting for a local controller"]
    fn two_forks_refuse_one_book_then_run_separately() -> Result<()> {
        let left = std::env::var("MULLIGAN_LEFT")?;
        let right = std::env::var("MULLIGAN_RIGHT")?;
        assert_ne!(left, right);
        let (a, first, book) = crate::remote::connect(&left, 0)?;
        let (b, second) = crate::remote::open(&right, 0)?;
        // Offer the first notebook to the second controller before
        // publishing anything. Reopening gives an independent file lock.
        let wrong = fs::OpenOptions::new()
            .read(true)
            .write(true)
            .open(format!("/proc/self/fd/{}", first.as_raw_fd()))?;
        let error = crate::remote::claim(&wrong)
            .err()
            .ok_or("duplicate accepted")?;
        assert_eq!(error.to_string(), "notebook already in use");
        println!("second controller refused the first notebook");
        let other = crate::remote::claim(&second)?;
        for (stream, memory, item) in [(a, book, 501), (b, other, 502)] {
            let argv = [
                "/mulligan-agent".into(),
                "request".into(),
                "/tmp/session.sock".into(),
                "{test}".into(),
            ];
            let batch = Batch {
                tests: Some(vec![format!(r#"{{"tests":[{item}]}}"#)]),
                argv: &argv,
                dir: "/",
                timeout: 30000,
                report: None,
            };
            assert!(batch.dispatch(memory, stream, true)?);
            println!();
        }
        Ok(())
    }
}
