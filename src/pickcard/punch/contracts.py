from dataclasses import dataclass

from ..draftbook.contracts import MAX_PICKS, MAX_SHAFTS
from ..values import Invalid, fields, sequence, tag


def states(raw):
    data = []
    for row in sequence(raw, "pattern", 1, MAX_PICKS):
        names = [tag(shaft, "shaft") for shaft in sequence(row, "raised shafts", 0, MAX_SHAFTS)]
        if len(set(names)) != len(names):
            raise Invalid("a shaft occurs twice in one pick")
        data.append(names)
    return data


@dataclass(frozen=True)
class PunchOrder:
    card: str
    draft: str
    run: str
    frame: str
    maker: str
    picks: list

    @classmethod
    def read(cls, raw):
        fields(raw, ("card", "draft", "run", "frame", "maker", "pattern"))
        ids = [tag(raw[name], name) for name in ("card", "draft", "run", "frame", "maker")]
        return cls(*ids, states(raw["pattern"]))


def card_key(raw, optional=()):
    fields(raw, ("card",), optional)
    return tag(raw["card"], "card")
