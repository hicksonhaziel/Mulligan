//! Local VMM endpoint. Only the trusted controller shares the VMM's
//! process namespace and can open the sealed notebook through procfs.
use mulligan_notebook::{Book, SIZE};
use std::fs::{File, OpenOptions};
use std::io::{self, Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::net::UnixStream;
use std::time::Duration;

pub(super) fn claim(file: &File) -> io::Result<Book> {
    let fd = file.as_raw_fd();
    // SAFETY: these calls take integer arguments and a live descriptor.
    let seals = unsafe { libc::fcntl(fd, libc::F_GET_SEALS) };
    let needed = libc::F_SEAL_GROW | libc::F_SEAL_SHRINK;
    if seals < 0 || seals & needed != needed || file.metadata()?.len() != SIZE as u64 {
        return Err(io::Error::other("expected a size-sealed notebook"));
    }
    // SAFETY: the lock belongs to this open file description until drop.
    if unsafe { libc::flock(fd, libc::LOCK_EX | libc::LOCK_NB) } < 0 {
        return Err(io::Error::other("notebook already in use"));
    }
    // SAFETY: verified size and seals above.
    let book = unsafe { Book::map(file, 0)? };
    if book.valid() || book.epoch() != 0 || book.state() != 0 {
        return Err(io::Error::other("expected an unused notebook"));
    }
    book.init();
    Ok(book)
}

pub fn connect(path: &str, period: u64) -> io::Result<(UnixStream, File, Book)> {
    let (peer, file) = open(path, period)?;
    let book = claim(&file)?;
    Ok((peer, file, book))
}

pub(super) fn open(path: &str, period: u64) -> io::Result<(UnixStream, File)> {
    let mut peer = UnixStream::connect(path)?;
    let mut cred = std::mem::MaybeUninit::<libc::ucred>::uninit();
    let size = std::mem::size_of::<libc::ucred>() as libc::socklen_t;
    let mut len = size;
    // SAFETY: writable ucred and socklen_t buffers of the indicated sizes.
    if unsafe {
        libc::getsockopt(
            peer.as_raw_fd(),
            libc::SOL_SOCKET,
            libc::SO_PEERCRED,
            cred.as_mut_ptr().cast(),
            &mut len,
        )
    } != 0
        || len != size
    {
        return Err(io::Error::other("cannot identify the local VMM"));
    }
    // SAFETY: successful full-sized SO_PEERCRED response above.
    let pid = unsafe { cred.assume_init() }.pid;
    peer.set_read_timeout(Some(Duration::from_secs(10)))?;
    peer.write_all(b"RUN3")?;
    peer.write_all(&period.to_le_bytes())?;
    let mut fd = [0; 4];
    peer.read_exact(&mut fd)?;
    let fd = i32::from_le_bytes(fd);
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .open(format!("/proc/{pid}/fd/{fd}"))?;
    Ok((peer, file))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn sharing_a_book_between_two_forks_is_refused() {
        let original = Book::new_file().unwrap();
        let open = || {
            OpenOptions::new()
                .read(true)
                .write(true)
                .open(format!("/proc/self/fd/{}", original.as_raw_fd()))
                .unwrap()
        };
        let first = open();
        let job = claim(&first).unwrap();
        assert!(claim(&open()).is_err());
        drop(job);
        drop(first);
        assert!(claim(&open()).is_err());
    }
}
