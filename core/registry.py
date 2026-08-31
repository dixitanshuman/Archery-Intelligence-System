"""A tiny generic registry.

The framework's extension points - loaders, extractors, extraction strategies
and validators - are all "look something up by name and get a callable or class
back". Rather than four bespoke lookup tables, they share this one type.

This is what keeps the open/closed principle honest: adding a DOCX loader, an
OCR strategy or a new validation rule means *registering* something, never
editing the pipeline.
"""

from __future__ import annotations

from typing import Callable, Generic, Iterator, TypeVar

from core.errors import ConfigurationError

__all__ = ["Registry"]

T = TypeVar("T")


class Registry(Generic[T]):
    """Name-to-item mapping with decorator-style registration.

    >>> validators: Registry[Callable] = Registry("validator")
    >>> @validators.register("required")
    ... def _required(value):
    ...     return value is not None
    >>> validators.get("required")("x")
    True
    """

    __slots__ = ("_kind", "_items")

    def __init__(self, kind: str) -> None:
        self._kind = kind
        self._items: dict[str, T] = {}

    def register(self, name: str, item: T | None = None) -> Callable[[T], T] | T:
        """Register *item* under *name*.

        Usable directly (``reg.register("x", obj)``) or as a decorator
        (``@reg.register("x")``).

        Raises:
            ConfigurationError: If *name* is already taken. Silent shadowing of
                an extension point is a configuration bug worth surfacing.
        """
        if name in self._items:
            raise ConfigurationError(f"{self._kind} {name!r} is already registered")

        if item is not None:
            self._items[name] = item
            return item

        def decorator(target: T) -> T:
            self._items[name] = target
            return target

        return decorator

    def replace(self, name: str, item: T) -> None:
        """Register *item*, overwriting any existing entry.

        Intended for tests and for deliberately overriding a built-in.
        """
        self._items[name] = item

    def get(self, name: str) -> T:
        """Return the item registered under *name*.

        Raises:
            ConfigurationError: If nothing is registered under that name. The
                message lists what *is* available, which turns a typo in a
                schema definition into a one-line fix.
        """
        try:
            return self._items[name]
        except KeyError:
            available = ", ".join(sorted(self._items)) or "<none>"
            raise ConfigurationError(
                f"Unknown {self._kind} {name!r}. Registered: {available}"
            ) from None

    def maybe_get(self, name: str) -> T | None:
        """Return the item registered under *name*, or ``None``."""
        return self._items.get(name)

    def names(self) -> tuple[str, ...]:
        """Registered names, sorted."""
        return tuple(sorted(self._items))

    def __contains__(self, name: object) -> bool:
        return name in self._items

    def __iter__(self) -> Iterator[tuple[str, T]]:
        yield from sorted(self._items.items())

    def __len__(self) -> int:
        return len(self._items)

    def __repr__(self) -> str:
        return f"Registry({self._kind!r}, {len(self._items)} items)"
