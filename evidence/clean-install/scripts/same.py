"""Two builds of one program from two commits: `same.py OLD NEW OLD_ID NEW_ID`.

Puts the old commit and the old build ID into the new file. If nothing else
changed, the two files are then equal byte for byte.
"""

import re
import subprocess
import sys
from pathlib import Path

old, new = (Path(path).read_bytes() for path in sys.argv[1:3])
commits = [text.encode() for text in sys.argv[3:5]]
notes = [
    subprocess.check_output(["readelf", "-n", path], text=True) for path in sys.argv[1:3]
]
ids = [bytes.fromhex(re.search(r"Build ID: (\w+)", note)[1]) for note in notes]
differ = sum(a != b for a, b in zip(old, new, strict=True))
print(f"{len(new)} bytes, {differ} differ")
for before, after in (commits, ids):
    assert new.count(after) == old.count(before) == 1
    new = new.replace(after, before)
print("equal once the commit and the build ID are put back:", new == old)
sys.exit(new != old)
