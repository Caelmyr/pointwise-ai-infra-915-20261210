import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pickcard.ledger import Ledger
from pickcard.station import transact


def tile(pick=1, shaft="L", patch="a", ink=1, **changes):
    return {"pick": pick, "shaft": shaft, "patch": patch, "ink": ink, "event": f"{pick}-{shaft}-{patch}", **changes}


class LoomCase(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.path = Path(self.scratch.name) / "records.log"
        self.ledger = Ledger(self.path)

    def restart(self):
        self.ledger = Ledger(self.path)

    def work(self, name, **body):
        return transact(self.ledger, name, body)

    def draft(self, **changes):
        return self.work("draft-save", **({"draft": "fleur", "title": "Striped ribbon", "shafts": ["L", "R"],
                                          "picks": [1, 1, 1, 1], "lifts": [2, 2],
                                          "error_limit": {"num": 4, "den": 1}} | changes))

    def scan(self, *rows, run="sample"):
        return self.work("scan-add", draft="fleur", run=run, rows=list(rows))

    def frame(self, **changes):
        return self.work("frame-install", **({"frame": "table", "label": "Working plate", "slots": ["L", "R"],
                                             "max_open": 2} | changes))

    def card(self, **changes):
        return self.work("punch-file", **({"card": "fleur-1", "draft": "fleur", "frame": "table", "maker": "jin",
                                          "run": "sample", "pattern": [["L"], ["R"], ["L"], ["R"]]} | changes))

    def job(self, **changes):
        return self.work("weave-issue", **({"job": "morning", "card": "fleur-1", "technician": "lyn"} | changes))

    def swatch(self, **changes):
        return self.work("swatch-return", **({"receipt": "trace-1", "job": "morning", "frame": "table", "operator": "lyn",
                                              "masks": [1, 2, 1, 2]} | changes))
