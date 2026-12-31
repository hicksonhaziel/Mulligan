//! Watches every file of the demo machine, from inside it.
//!
//! `lookout list` prints one path per line and keeps what it saw in memory.
//! `lookout watch` says ten times a second which of those files are gone or
//! changed. The list is made before the mark, so a watch that starts after a
//! rewind compares with the marked files, however fast somebody deletes them.
//! The page draws only what this program reports. It keeps running after its
//! own file is deleted, because it is already in memory, and it falls silent
//! when the kernel does.

use std::collections::BTreeSet;
use std::fs::{self, Metadata};
use std::io::{self, Write};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::thread::sleep;
use std::time::Duration;

const PAUSE: Duration = Duration::from_millis(100);
/// New files are named up to this many. The rest are only counted.
const NAMED: usize = 60;
/// Where the kernel or this demo keeps things that are not on the disk.
const OUTSIDE: [&str; 6] = ["/proc", "/sys", "/dev", "/run", "/tmp", "/lookout"];

/// Where `list` leaves what it saw. It is memory, not disk.
const KEPT: &str = "/run/lookout";

/// What tells one version of a file from another.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
struct Look {
    file: u64,
    size: u64,
    written: (i64, i64),
}

impl Look {
    fn of(meta: &Metadata) -> Self {
        Self {
            file: meta.ino(),
            size: meta.size(),
            written: (meta.mtime(), meta.mtime_nsec()),
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum State {
    Same,
    Changed,
    Gone,
}

struct Seen {
    path: PathBuf,
    look: Look,
    state: State,
}

struct Folder {
    path: PathBuf,
    written: (i64, i64),
}

#[derive(Default)]
struct Ground {
    files: Vec<Seen>,
    folders: Vec<Folder>,
}

impl Ground {
    /// Every file and link below `root`, in an order that depends only on
    /// the names. The page and the machine count in the same order.
    fn walk(root: &Path, outside: &[&str]) -> Self {
        let mut ground = Self::default();
        ground.add(root, outside);
        ground.files.sort_by(|a, b| a.path.cmp(&b.path));
        ground
    }

    fn add(&mut self, folder: &Path, outside: &[&str]) {
        let Ok(meta) = fs::symlink_metadata(folder) else {
            return;
        };
        self.folders.push(Folder {
            path: folder.to_owned(),
            written: (meta.mtime(), meta.mtime_nsec()),
        });
        let Ok(entries) = fs::read_dir(folder) else {
            return;
        };
        for path in entries.flatten().map(|entry| entry.path()) {
            if outside.iter().any(|one| path == Path::new(one)) {
                continue;
            }
            let Ok(meta) = fs::symlink_metadata(&path) else {
                continue;
            };
            if meta.is_dir() {
                self.add(&path, outside);
            } else {
                self.files.push(Seen {
                    path,
                    look: Look::of(&meta),
                    state: State::Same,
                });
            }
        }
    }

    /// One line for each folder and file, for `read`.
    fn write(&self, out: &mut impl Write) -> io::Result<()> {
        for one in &self.folders {
            let (second, part) = one.written;
            writeln!(out, "d 0 0 {second} {part} {}", one.path.display())?;
        }
        for one in &self.files {
            let (second, part) = one.look.written;
            let Look { file, size, .. } = one.look;
            writeln!(
                out,
                "f {file} {size} {second} {part} {}",
                one.path.display()
            )?;
        }
        out.flush()
    }

    fn read(text: &str) -> Option<Self> {
        let mut ground = Self::default();
        for line in text.lines() {
            let mut parts = line.splitn(6, ' ');
            let kind = parts.next()?;
            let file = parts.next()?.parse().ok()?;
            let size = parts.next()?.parse().ok()?;
            let written = (parts.next()?.parse().ok()?, parts.next()?.parse().ok()?);
            let path = PathBuf::from(parts.next()?);
            if kind == "d" {
                ground.folders.push(Folder { path, written });
            } else {
                ground.files.push(Seen {
                    path,
                    look: Look {
                        file,
                        size,
                        written,
                    },
                    state: State::Same,
                });
            }
        }
        Some(ground)
    }

    /// Which files are different from the last look, by their number.
    fn look(&mut self) -> Vec<(usize, State)> {
        let mut news = Vec::new();
        for (number, seen) in self.files.iter_mut().enumerate() {
            let state = match fs::symlink_metadata(&seen.path) {
                Err(_) => State::Gone,
                Ok(meta) if Look::of(&meta) == seen.look => State::Same,
                Ok(_) => State::Changed,
            };
            if state != seen.state {
                seen.state = state;
                news.push((number, state));
            }
        }
        news
    }

    /// Files that were not there at the start, in folders that were.
    fn arrivals(&self, outside: &[&str]) -> BTreeSet<PathBuf> {
        let mut found = BTreeSet::new();
        for folder in &self.folders {
            let Ok(meta) = fs::symlink_metadata(&folder.path) else {
                continue;
            };
            if (meta.mtime(), meta.mtime_nsec()) == folder.written {
                continue;
            }
            let Ok(entries) = fs::read_dir(&folder.path) else {
                continue;
            };
            for path in entries.flatten().map(|entry| entry.path()) {
                let known = self
                    .files
                    .binary_search_by(|seen| seen.path.as_path().cmp(&path))
                    .is_ok()
                    || self.folders.iter().any(|one| one.path == path)
                    || outside.iter().any(|one| path == Path::new(one));
                if !known {
                    found.insert(path);
                }
            }
        }
        found
    }
}

/// A path as a JSON string. Names come from whoever broke the machine.
fn quoted(path: &Path) -> String {
    let mut out = String::from("\"");
    for one in path.to_string_lossy().chars() {
        match one {
            '"' | '\\' => {
                out.push('\\');
                out.push(one);
            }
            one if one.is_control() => out.push('?'),
            one => out.push(one),
        }
    }
    out.push('"');
    out
}

fn numbers(news: &[(usize, State)], wanted: State) -> String {
    let some: Vec<String> = news
        .iter()
        .filter(|(_, state)| *state == wanted)
        .map(|(number, _)| number.to_string())
        .collect();
    some.join(",")
}

fn first_word(path: &str) -> String {
    fs::read_to_string(path)
        .ok()
        .and_then(|text| text.split_whitespace().next().map(str::to_owned))
        .unwrap_or_default()
}

fn processes() -> usize {
    fs::read_dir("/proc").map_or(0, |entries| {
        entries
            .flatten()
            .filter(|entry| entry.file_name().to_string_lossy().parse::<u32>().is_ok())
            .count()
    })
}

fn watch() -> io::Result<()> {
    let text = fs::read_to_string(KEPT)?;
    let mut ground = Ground::read(&text).ok_or(io::ErrorKind::InvalidData)?;
    let mut out = io::stdout().lock();
    writeln!(
        out,
        "{{\"files\":{},\"boot\":{}}}",
        ground.files.len(),
        quoted(Path::new(&first_word("/proc/sys/kernel/random/boot_id")))
    )?;
    out.flush()?;
    let mut before = BTreeSet::new();
    for beat in 1_u64.. {
        let news = ground.look();
        write!(
            out,
            "{{\"beat\":{beat},\"up\":{},\"processes\":{}",
            first_word("/proc/uptime").parse::<f64>().unwrap_or(0.0),
            processes()
        )?;
        for (name, state) in [
            ("gone", State::Gone),
            ("changed", State::Changed),
            ("same", State::Same),
        ] {
            let some = numbers(&news, state);
            if !some.is_empty() {
                write!(out, ",\"{name}\":[{some}]")?;
            }
        }
        let arrivals = ground.arrivals(&OUTSIDE);
        if arrivals != before {
            let names: Vec<String> = arrivals.iter().take(NAMED).map(|one| quoted(one)).collect();
            write!(
                out,
                ",\"new\":{},\"names\":[{}]",
                arrivals.len(),
                names.join(",")
            )?;
            before = arrivals;
        }
        writeln!(out, "}}")?;
        out.flush()?;
        sleep(PAUSE);
    }
    Ok(())
}

fn list(root: &Path) -> io::Result<()> {
    let ground = Ground::walk(root, &OUTSIDE);
    ground.write(&mut io::BufWriter::new(fs::File::create(KEPT)?))?;
    let mut out = io::BufWriter::new(io::stdout().lock());
    for seen in &ground.files {
        writeln!(out, "{}", seen.path.display())?;
    }
    out.flush()
}

fn main() {
    let done = match std::env::args().nth(1).as_deref() {
        Some("list") => list(Path::new("/")),
        Some("watch") => watch(),
        _ => Err(io::Error::other("usage: mulligan-lookout list | watch")),
    };
    match done {
        Ok(()) => {}
        // The reader of a watch hangs up on a rewind. That is its ordinary end.
        Err(error) if error.kind() == io::ErrorKind::BrokenPipe => {}
        Err(error) => {
            eprintln!("{error}");
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn yard(name: &str) -> PathBuf {
        let root = std::env::temp_dir().join(format!("lookout-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(root.join("b/deep")).unwrap();
        for file in ["b/deep/one", "b/two", "a"] {
            fs::write(root.join(file), file).unwrap();
        }
        root
    }

    #[test]
    fn reports_what_went_changed_and_came_back() {
        let root = yard("news");
        let mut ground = Ground::walk(&root, &[]);
        assert_eq!(ground.files.len(), 3);
        assert!(ground.look().is_empty());
        fs::write(root.join("a"), "longer than before").unwrap();
        fs::remove_dir_all(root.join("b/deep")).unwrap();
        assert_eq!(ground.look(), [(0, State::Changed), (1, State::Gone)]);
        assert!(ground.look().is_empty());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_kept_list_still_sees_what_changed_before_it_was_read() {
        let root = yard("kept");
        let mut kept = Vec::new();
        Ground::walk(&root, &[]).write(&mut kept).unwrap();
        fs::remove_file(root.join("b/two")).unwrap();
        let mut ground = Ground::read(std::str::from_utf8(&kept).unwrap()).unwrap();
        assert_eq!(ground.folders.len(), 3);
        assert_eq!(ground.look(), [(2, State::Gone)]);
        assert!(Ground::read("f 1 2").is_none());
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn names_only_what_arrived() {
        let root = yard("new");
        let ground = Ground::walk(&root, &[]);
        assert!(ground.arrivals(&[]).is_empty());
        fs::write(root.join("b/guest"), "").unwrap();
        let found: Vec<_> = ground.arrivals(&[]).into_iter().collect();
        assert_eq!(found, [root.join("b/guest")]);
        assert!(
            ground
                .arrivals(&[root.join("b/guest").to_str().unwrap()])
                .is_empty()
        );
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_name_cannot_leave_its_string() {
        assert_eq!(quoted(Path::new("a\"b\\c\n")), r#""a\"b\\c?""#);
    }
}
