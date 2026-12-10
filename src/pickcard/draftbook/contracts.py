from dataclasses import dataclass
from fractions import Fraction

from ..values import Invalid, fields, integer, sequence, tag, word

MAX_PICKS = 128
MAX_SHAFTS = 16


@dataclass(frozen=True)
class Draft:
    code: str
    title: str
    shafts: tuple[str, ...]
    picks: tuple[int, ...]
    lifts: tuple[int, ...]
    error_limit: Fraction

    @classmethod
    def read(cls, raw):
        fields(raw, ("draft", "title", "shafts", "picks", "lifts", "error_limit"))
        shafts = tuple(tag(name, "shaft") for name in sequence(raw["shafts"], "shafts", 1, MAX_SHAFTS))
        if len(set(shafts)) != len(shafts):
            raise Invalid("shaft names must be distinct")
        picks = tuple(integer(value, "per-pick budget", 0, len(shafts)) for value in
                      sequence(raw["picks"], "picks", 1, MAX_PICKS))
        lifts = tuple(integer(value, "shaft lift budget", 0, len(picks)) for value in
                      sequence(raw["lifts"], "lifts", len(shafts), len(shafts)))
        ceiling = raw["error_limit"]
        fields(ceiling, ("num", "den"))
        maximum = Fraction(integer(ceiling["num"], "error numerator"), integer(ceiling["den"], "error denominator", 1))
        if sum(picks) != sum(lifts):
            raise Invalid("pick and shaft budgets have different totals")
        return cls(tag(raw["draft"], "draft"), word(raw["title"], "title"), shafts, picks, lifts, maximum)


def key(raw, optional=()):
    fields(raw, ("draft",), optional)
    return tag(raw["draft"], "draft")
