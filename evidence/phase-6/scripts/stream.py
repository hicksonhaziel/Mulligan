"""Exercise interactive framing against real host and agent processes."""

import socket
import sys
import tempfile
from pathlib import Path
from threading import Thread

from mulligan.engine import Engine

binary = Path(sys.argv[1])
host = binary / "mulligan-host"
agent = binary / "mulligan-agent"
offline = ["--offline", agent]
cmd = [sys.executable, "-c", "import sys; print('x'*int(sys.argv[1]),end='')", "{test}"]
with Engine(host, offline, cmd) as engine:
    for size in (0, 270000, 1):
        r = engine.request(str(size))
        assert r.outcome == "pass" and r.omitted == max(0, size - 262144)
        assert r.output == b"x" * min(size, 262144)
        print("job", engine.seq, r.outcome, len(r.output), r.omitted)
    try:
        engine.request("1\n2")
    except ValueError:
        print("multiline order rejected")
    else:
        raise AssertionError

with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as listener:
    name = str(Path(tmp) / "session")
    listener.bind(name)
    listener.listen()
    listener.settimeout(5)

    def answer():
        conn, _ = listener.accept()
        with conn:
            assert conn.recv(16) == b"12,13"
            assert conn.recv(1) == b""
            conn.sendall(b"line\n\x00end")

    server = Thread(target=answer)
    server.start()
    with Engine(host, offline, [agent, "request", name, "{test}"]) as engine:
        reply = engine.request("12,13")
        assert reply.output == b"line\n\x00end" and reply.outcome == "pass"
        print("socket order and binary answer intact")
    server.join()

try:
    with Engine(host, offline, ["/bin/false"]) as engine:
        assert engine.request("fail").outcome == "exit-1"
except RuntimeError:
    print("failed command fails the batch")
else:
    raise AssertionError
