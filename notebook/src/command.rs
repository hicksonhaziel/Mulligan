//! One absolute working directory and a nonempty argv. NUL is the only
//! byte that cannot occur inside a Unix argument.
use super::{Book, JOB, RING, Task, checksum};
use std::ffi::{OsStr, OsString};
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::path::PathBuf;

const DATA: usize = JOB + 40;
#[derive(Debug, PartialEq, Eq)]
pub struct Job {
    pub directory: PathBuf,
    pub argv: Vec<OsString>,
}

impl Job {
    pub fn encode(&self) -> Result<Vec<u8>, &'static str> {
        if !self.directory.is_absolute() || self.argv.first().is_none_or(|s| s.is_empty()) {
            return Err("need an absolute directory and a command");
        }
        let mut bytes = Vec::new();
        for part in
            std::iter::once(self.directory.as_os_str()).chain(self.argv.iter().map(OsStr::new))
        {
            if part.as_bytes().contains(&0) || bytes.len() + part.len() + 1 > RING - DATA {
                return Err("job contains NUL or exceeds the command area");
            }
            bytes.extend(part.as_bytes());
            bytes.push(0);
        }
        Ok(bytes)
    }
}

impl Book {
    pub fn command(&self, epoch: u64, seq: u64, job: &Job) -> Result<(), &'static str> {
        if epoch <= self.epoch() || !self.valid() {
            return Err("stale publication or wrong version");
        }
        let body = job.encode()?;
        for (i, part) in body.chunks(8).enumerate() {
            let mut word = [0; 8];
            word[..part.len()].copy_from_slice(part);
            self.set(DATA + i * 8, u64::from_le_bytes(word));
        }
        self.set(JOB + 24, body.len() as u64);
        self.set(
            JOB + 32,
            checksum(epoch, seq, Task::Command as u64, 0, &body),
        );
        self.publish(epoch, seq, Task::Command);
        Ok(())
    }

    pub fn read_command(&self, epoch: u64, seq: u64) -> Option<Job> {
        let expected = Some((epoch, seq, Task::Command));
        if self.job() != expected {
            return None;
        }
        let n = usize::try_from(self.get(JOB + 24)).ok()?;
        if n > RING - DATA {
            return None;
        }
        let mut body = Vec::with_capacity(n + 7);
        for i in (0..n).step_by(8) {
            body.extend(self.get(DATA + i).to_le_bytes());
        }
        body.truncate(n);
        if checksum(epoch, seq, Task::Command as u64, 0, &body) != self.get(JOB + 32)
            || self.job() != expected
        {
            return None;
        }
        let mut fields = body
            .strip_suffix(&[0])?
            .split(|b| *b == 0)
            .map(|s| OsString::from_vec(s.to_vec()));
        let job = Job {
            directory: fields.next()?.into(),
            argv: fields.collect(),
        };
        job.encode().ok()?;
        Some(job)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reject_a_previous_command_even_with_the_current_header() {
        let file = Book::new_file().unwrap();
        // SAFETY: new sealed file.
        let book = unsafe { Book::map(&file, 0).unwrap() };
        book.init();
        let mut job = Job {
            directory: "/tmp".into(),
            argv: vec!["one".into(), "".into(), OsString::from_vec(vec![255])],
        };
        book.command(1, 42, &job).unwrap();
        assert_eq!(book.read_command(1, 42), Some(job));
        let previous: Vec<_> = (JOB + 24..DATA + 16)
            .step_by(8)
            .map(|i| (i, book.get(i)))
            .collect();
        job = Job {
            directory: "/tmp".into(),
            argv: vec!["two".into()],
        };
        assert!(book.command(1, 42, &job).is_err());
        book.command(2, 42, &job).unwrap();
        assert_eq!(book.read_command(2, 42), Some(job));
        for (i, v) in previous {
            book.set(i, v);
        }
        assert!(book.read_command(2, 42).is_none());
        book.set(JOB + 24, u64::MAX);
        assert!(book.read_command(2, 42).is_none());
        book.set(8, 2);
        assert!(!book.valid());
    }

    #[test]
    fn the_command_must_fit_before_the_ring() {
        let mut job = Job {
            directory: "/".into(),
            argv: vec!["p".repeat(RING - DATA - 3).into()],
        };
        assert_eq!(job.encode().unwrap().len(), RING - DATA);
        job.argv.push("".into());
        assert!(job.encode().is_err());
        job.argv = vec!["bad\0arg".into()];
        assert!(job.encode().is_err());
    }
}
