from dataclasses import dataclass

from ..draftbook.contracts import MAX_PICKS
from ..values import fields, integer, sequence, tag


@dataclass(frozen=True)
class Return:
    receipt: str
    job: str
    frame: str
    operator: str
    masks: tuple[int, ...]

    @classmethod
    def read(cls, raw):
        names = "receipt", "job", "frame", "operator"
        fields(raw, (*names, "masks"))
        hardware = tuple(integer(item, "mask", 0, 65535) for item in sequence(raw["masks"], "masks", 1, MAX_PICKS))
        return cls(*(tag(raw[key], key) for key in names), hardware)

    def export(self):
        return {"receipt": self.receipt, "job": self.job, "frame": self.frame,
                "operator": self.operator, "masks": list(self.masks)}


def receipt_key(raw):
    fields(raw, ("receipt",))
    return tag(raw["receipt"], "receipt")
