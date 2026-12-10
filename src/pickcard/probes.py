import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .ledger import Ledger
from .station import transact
from .tiles.distill import physical_cells


def example(draft, rows):
    return {"draft": draft, "title": "Practice bookmark", "picks": [1] * rows,
            "shafts": ["L", "R"], "lifts": [(rows + 1) // 2, rows // 2], "error_limit": {"num": rows, "den": 1}}


def panel(count, per_cell):
    for pick in range(1, count + 1):
        for side in ("L", "R"):
            for index in range(per_cell):
                token = f"t{pick}-{side}-{index}"
                yield {"pick": pick, "shaft": side, "patch": token, "event": token, "ink": (pick + index) % 2}


def demo(ledger):
    def desk(name, **request):
        return transact(ledger, name, request)

    desk("draft-save", **example("bookmark", 3))
    desk("scan-add", draft="bookmark", run="class", rows=list(panel(3, 3)))
    desk("frame-install", frame="desk", label="Teaching board", slots=["L", "R"], max_open=2)
    desk("punch-file", card="bookmark-1", draft="bookmark", run="class", frame="desk", maker="Yu",
         pattern=[["L"], ["R"], ["L"]])
    desk("weave-issue", job="showcase", card="bookmark-1", technician="Min")
    completed = desk("swatch-return", receipt="swatch-1", job="showcase", frame="desk", operator="Min", masks=[1, 2, 1])
    return {"density": desk("density", draft="bookmark", run="class"),
            "card": desk("job-card", job="showcase"), "swatch": completed,
            "grid": desk("swatch-grid", receipt="swatch-1")}


def bench(size, count):
    picks = min(size, 128)
    with TemporaryDirectory() as directory:
        ledger = Ledger(Path(directory) / "bench.log")
        transact(ledger, "draft-save", example("performance", picks))
        rows = list(panel(picks, 20))
        transact(ledger, "scan-add", {"draft": "performance", "run": "bench", "rows": rows})
        started = perf_counter()
        for _ in range(count):
            last = transact(ledger, "density", {"draft": "performance", "run": "bench"})
        elapsed = perf_counter() - started
    return {"picks": picks, "patches": last["overview"]["patches_seen"], "reads": count, "elapsed_s": round(elapsed, 6)}


def fuzz(rounds, seed):
    rng = random.Random(seed)
    observed = 0
    for _ in range(rounds):
        rows = [dict(row, usable=rng.choice((True, True, False))) for row in panel(rng.randrange(1, 20), 3)]
        before = physical_cells(rows)
        rng.shuffle(rows)
        if before != physical_cells(rows):
            raise RuntimeError("patch resolution depended on arrival order")
        observed += len(rows)
    return {"rounds": rounds, "seed": seed, "events": observed, "result": "patch identities unchanged"}
