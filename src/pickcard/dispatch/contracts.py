from dataclasses import asdict, dataclass

from ..values import fields, tag


@dataclass(frozen=True)
class JobOrder:
    job: str
    card: str
    technician: str

    @classmethod
    def read(cls, raw):
        keys = "job", "card", "technician"
        fields(raw, keys)
        return cls(*(tag(raw[key], key) for key in keys))

    def export(self):
        return asdict(self)


def job_key(raw, optional=()):
    fields(raw, ("job",), optional)
    return tag(raw["job"], "job")


def dispatch_filter(raw):
    fields(raw, (), ("frame", "technician", "phase"))
    return tuple(tag(raw[name], name) if name in raw else None for name in ("frame", "technician", "phase"))
