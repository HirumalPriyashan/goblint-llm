"""Name -> Method class."""

from __future__ import annotations

METHODS: dict = {}


def register(cls):
    if not cls.name:
        raise ValueError(f"{cls.__name__} needs a name")
    METHODS[cls.name] = cls
    return cls


def get(name: str):
    if name not in METHODS:
        raise KeyError(f"unknown method {name!r}; available: {', '.join(sorted(METHODS))}")
    return METHODS[name]


def create(name: str, options: dict = None):
    return get(name)(options)


def available() -> dict:
    return {name: cls for name, cls in sorted(METHODS.items())}
