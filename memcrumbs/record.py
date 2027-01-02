"""`@record` makes a class of named fields as `dataclasses.dataclass` does, without loading that module: it takes as long as
a lookup's whole search, and every lookup would wait for it."""
_NEW = object()


class _Fields:
    """What `dataclasses` looks for in a class (`replace`, `asdict` and `fields` do), made when it looks."""

    def __get__(self, obj, cls):
        from dataclasses import dataclass, field
        given = {n: field(default_factory=list) if v is _NEW else v for n, v in cls._given.items()}
        return dataclass(type(cls.__name__, (), {"__annotations__": dict(cls.__annotations__), **given})).__dataclass_fields__


def _repr(self):
    return "%s(%s)" % (type(self).__qualname__, ", ".join("%s=%r" % (n, getattr(self, n)) for n in self.__match_args__))


def _eq(self, other):
    if other.__class__ is not self.__class__:
        return NotImplemented
    return all(getattr(self, n) == getattr(other, n) for n in self.__match_args__)


def record(cls):
    """The fields are the annotated names, in order. A default of [] is a new list each time."""
    names = tuple(cls.__annotations__)
    given = {n: _NEW if isinstance(cls.__dict__[n], list) else cls.__dict__[n] for n in names if n in cls.__dict__}
    heads = ", ".join(n + ("=_given[%r]" % n if n in given else "") for n in names)
    sets = "".join("\n    self.%s = %s" % (n, "[] if %s is _new else %s" % (n, n) if given.get(n) is _NEW else n)
                   for n in names)
    made = {"_given": given, "_new": _NEW}
    exec("def __init__(self, %s):%s" % (heads, sets), made)
    cls.__init__, cls.__repr__, cls.__eq__, cls.__hash__ = made["__init__"], _repr, _eq, None
    cls.__match_args__, cls._given, cls.__dataclass_fields__ = names, given, _Fields()
    for n, v in given.items():
        if v is _NEW:
            delattr(cls, n)
    return cls
