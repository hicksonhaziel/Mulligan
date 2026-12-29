use mulligan_notebook::{Job, LIMIT};
use std::collections::VecDeque;
use std::io::{self, Read};
use std::os::unix::process::ExitStatusExt;
use std::process::{Command, Stdio};

pub fn execute(job: Job) -> (u64, Vec<u8>, u64) {
    match run(job) {
        Ok(result) => result,
        Err(e) => (
            512 + e.raw_os_error().unwrap_or(0) as u64,
            e.to_string().into_bytes(),
            0,
        ),
    }
}

fn run(job: Job) -> io::Result<(u64, Vec<u8>, u64)> {
    // One pipe preserves the order of writes. Keep reading after the
    // notebook fills so a verbose process can finish normally.
    let (mut reader, writer) = io::pipe()?;
    let mut child = Command::new(&job.argv[0])
        .args(&job.argv[1..])
        .current_dir(job.directory)
        .env_remove("MULLIGAN_CONTROL")
        .env_remove("MULLIGAN_BOOK")
        .stdin(Stdio::null())
        .stdout(writer.try_clone()?)
        .stderr(writer)
        .spawn()?;
    let mut tail = VecDeque::new();
    let mut omitted = 0;
    let mut buf = [0; 16384];
    loop {
        match reader.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                let discard = (tail.len() + n).saturating_sub(LIMIT);
                tail.drain(..discard);
                omitted += discard as u64;
                tail.extend(&buf[..n]);
            }
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(e);
            }
        }
    }
    let status = child.wait()?;
    let code = status
        .code()
        .unwrap_or_else(|| 256 + status.signal().expect("terminated child"));
    Ok((code as u64, tail.into(), omitted))
}
