from dataclasses import asdict, dataclass

from ..draftbook.contracts import MAX_PICKS
from ..values import Invalid, boolean, fields, integer, sequence, tag


@dataclass(frozen=True)
class Tile:
    pick: int
    shaft: str
    patch: str
    event: str
    ink: int
    usable: bool

    @classmethod
    def read(cls, raw):
        fields(raw, ("pick", "shaft", "patch", "event", "ink"), ("usable",))
        return cls(integer(raw["pick"], "pick", 1, MAX_PICKS), tag(raw["shaft"], "shaft"),
                   tag(raw["patch"], "patch"), tag(raw["event"], "event"), integer(raw["ink"], "ink", 0, 1),
                   boolean(raw.get("usable", True), "usable"))

    def export(self):
        return asdict(self)


def shipment(raw):
    fields(raw, ("draft", "run", "rows"))
    return (tag(raw["draft"], "draft"), tag(raw["run"], "run"),
            [None if row is None else Tile.read(row) for row in sequence(raw["rows"], "rows", 1)])


def scan_key(raw, optional=()):
    fields(raw, ("draft", "run"), optional)
    return tag(raw["draft"], "draft"), tag(raw["run"], "run")


def selectors(raw, book):
    pick = integer(raw["pick"], "pick", 1, len(book["picks"])) if "pick" in raw else None
    shaft = tag(raw["shaft"], "shaft") if "shaft" in raw else None
    if shaft and shaft not in book["shafts"]:
        raise Invalid("shaft is not in the draft")
    return pick, shaft
