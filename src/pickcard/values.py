import re
from fractions import Fraction


class Invalid(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def fields(row, required=(), optional=()):
    if not isinstance(row, dict):
        raise Invalid("expected an object")
    missing = set(required) - row.keys()
    extra = row.keys() - set(required) - set(optional)
    if missing or extra:
        raise Invalid(f"missing fields {sorted(missing)}; unknown fields {sorted(extra)}")


def tag(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
        raise Invalid(f"invalid {field} identity")
    return value


def word(value, field):
    if not isinstance(value, str) or not 0 < len(value) <= 120 or not value.isprintable():
        raise Invalid(f"invalid {field} label")
    return value


def integer(value, field, low=0, high=1000000):
    if type(value) is not int or not low <= value <= high:
        raise Invalid(f"{field} must be an integer in [{low},{high}]")
    return value


def boolean(value, field):
    if type(value) is not bool:
        raise Invalid(f"{field} must be true or false")
    return value


def sequence(value, field, least=0, most=12000):
    if not isinstance(value, list) or not least <= len(value) <= most:
        raise Invalid(f"{field} needs a list of size {least} through {most}")
    return value


def required(mapping, code, kind):
    if code not in mapping:
        raise Invalid(f"unknown {kind} {code}", 404)
    return mapping[code]


def exact(numerator, denominator=1):
    f = Fraction(numerator, denominator)
    return {"num": f.numerator, "den": f.denominator}
