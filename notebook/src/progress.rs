//! Diagnostic output survives even if the guest stops mid-write.
//! Never use it to infer a successful result.
use super::{Book, LIMIT, RING, Task};

const LABEL: usize = 256;
const TOTAL: usize = LABEL + 16;
const WINDOW: usize = LIMIT * 2;

fn base(seq: u64) -> usize {
    // Two unused slots, separate from the final checksummed record.
    if Book::slot(seq) < RING + WINDOW {
        RING + WINDOW
    } else {
        RING
    }
}

impl Book {
    pub fn start_output(&self, epoch: u64, seq: u64) {
        self.set(TOTAL, 0);
        self.set(LABEL + 8, seq);
        self.set(LABEL, epoch);
    }

    pub fn append_output(&self, seq: u64, bytes: &[u8]) {
        for chunk in bytes.chunks(LIMIT) {
            let total = self.get(TOTAL);
            let mut at = total as usize % WINDOW;
            let mut rest = chunk;
            // The spare half protects the last published tail if interrupted.
            while !rest.is_empty() {
                let offset = base(seq) + (at & !7);
                let skip = at % 8;
                let n = rest.len().min(8 - skip);
                let mut word = if skip == 0 {
                    [0; 8]
                } else {
                    self.get(offset).to_le_bytes()
                };
                word[skip..skip + n].copy_from_slice(&rest[..n]);
                self.set(offset, u64::from_le_bytes(word));
                at = (at + n) % WINDOW;
                rest = &rest[n..];
            }
            self.set(TOTAL, total + chunk.len() as u64);
        }
    }

    /// Read only at the park barrier or after the offline writer has exited.
    pub fn incomplete(&self, epoch: u64, seq: u64) -> (Vec<u8>, u64) {
        if self.job() != Some((epoch, seq, Task::Command))
            || self.get(LABEL) != epoch
            || self.get(LABEL + 8) != seq
        {
            return (Vec::new(), 0);
        }
        let total = self.get(TOTAL);
        let omitted = total.saturating_sub(LIMIT as u64);
        let mut out = Vec::with_capacity((total - omitted) as usize);
        let mut offset = omitted;
        while offset < total {
            let at = offset as usize % WINDOW;
            let word = self.get(base(seq) + (at & !7)).to_le_bytes();
            let skip = at % 8;
            let n = (total - offset).min((8 - skip) as u64) as usize;
            out.extend_from_slice(&word[skip..skip + n]);
            offset += n as u64;
        }
        (out, omitted)
    }
}

#[test]
fn progress_survives_wrapping_and_a_crash_during_final_publication() {
    let file = Book::new_file().unwrap();
    // SAFETY: a sealed file for the whole test.
    let book = unsafe { Book::map(&file, 0).unwrap() };
    book.init();
    let data: Vec<_> = (0..WINDOW + 41).map(|n| (n % 239) as u8).collect();
    for seq in [1, 2, 15] {
        book.publish(seq, seq, Task::Command);
        assert_eq!(book.incomplete(seq, seq), (vec![], 0));
        book.begin();
        book.start_output(seq, seq);
        for part in data.chunks(8119) {
            book.append_output(seq, part);
        }
        book.finish(0, &data, || {
            let (tail, omitted) = book.incomplete(seq, seq);
            assert_eq!(tail, data[data.len() - LIMIT..]);
            assert_eq!(omitted, (data.len() - LIMIT) as u64);
            assert!(book.read(seq, seq).is_err());
        });
    }
}
