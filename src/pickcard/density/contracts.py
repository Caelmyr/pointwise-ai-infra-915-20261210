from dataclasses import dataclass

from ..draftbook.contracts import MAX_PICKS
from ..values import boolean, fields, integer, sequence, tag


@dataclass(frozen=True)
class Ask:
    draft: str
    run: str
    detail: bool

    @classmethod
    def read(cls, raw):
        fields(raw, ("draft", "run"), ("detail",))
        return cls(tag(raw["draft"], "draft"), tag(raw["run"], "run"), boolean(raw.get("detail", False), "detail"))


def bounds(raw):
    fields(raw, ("draft", "run", "first_pick", "last_pick"))
    start = integer(raw["first_pick"], "first_pick", 1, MAX_PICKS)
    stop = integer(raw["last_pick"], "last_pick", start, MAX_PICKS)
    return Ask.read({k: raw[k] for k in ("draft", "run")}), start, stop


def runs(raw):
    fields(raw, ("draft", "runs"))
    keys = dict.fromkeys(tag(run, "run") for run in sequence(raw["runs"], "runs", 1, 32))
    return tag(raw["draft"], "draft"), list(keys)
