import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path

TABLES = "drafts", "tiles", "frames", "cards", "jobs", "swatches", "autocards"


def canonical(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def recover(handle):
    state = {name: {} for name in TABLES}
    complete = 0
    commits = 0
    for line in handle:
        if not line.endswith(b"\n"):
            break
        checksum, separator, body = line[:-1].partition(b" ")
        if not separator or checksum != hashlib.sha256(body).hexdigest().encode():
            raise OSError("loom ledger record checksum disagrees")
        patch = json.loads(body)
        for name, rows in patch.items():
            state[name].update(rows)
        complete += len(line)
        commits += 1
    return state, complete, commits


class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def open(self, write=False):
        with self.path.open("a+b") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            handle.seek(0)
            current, complete, commits = recover(handle)
            update = {name: rows.copy() for name, rows in current.items()}
            yield update, commits
            if not write:
                return
            patch = {name: {key: row for key, row in rows.items() if current[name].get(key) != row}
                     for name, rows in update.items()}
            changed = {name: rows for name, rows in patch.items() if rows}
            if changed:
                body = canonical(changed)
                record = hashlib.sha256(body).hexdigest().encode() + b" " + body + b"\n"
                handle.truncate(complete)
                handle.write(record)
                handle.flush()
                os.fsync(handle.fileno())
