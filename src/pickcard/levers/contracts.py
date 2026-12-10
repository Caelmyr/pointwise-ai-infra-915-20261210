from dataclasses import dataclass

from ..draftbook.contracts import MAX_SHAFTS
from ..values import Invalid, fields, integer, sequence, tag, word


@dataclass(frozen=True)
class Frame:
    code: str
    label: str
    slots: tuple[str, ...]
    max_open: int

    @classmethod
    def read(cls, raw):
        fields(raw, ("frame", "label", "slots", "max_open"))
        names = tuple(tag(label, "shaft") for label in sequence(raw["slots"], "slots", 1, MAX_SHAFTS))
        if len(set(names)) != len(names):
            raise Invalid("lever frame repeats a shaft label")
        return cls(tag(raw["frame"], "frame"), word(raw["label"], "label"), names,
                   integer(raw["max_open"], "max_open", 1, len(names)))


def frame_key(raw, optional=()):
    fields(raw, ("frame",), optional)
    return tag(raw["frame"], "frame")


def proposed(raw):
    fields(raw, ("frame", "draft"))
    return tag(raw["frame"], "frame"), tag(raw["draft"], "draft")
