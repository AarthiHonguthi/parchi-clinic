"""Which hospital (clinic row) the current work belongs to (plan 0013).

The hospital is the top entity: its staff, patients, shelf, stock and messages carry its
clinic_id. A signed-in request runs as the staff member's hospital (set by auth `require`).
Public links and the workers look the hospital up from the row they act on and run inside
`use(clinic_id)`. Outside both, the demo hospital (config.CLINIC_ID) is the default.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from app import config

_current: ContextVar[int] = ContextVar("clinic_id", default=config.CLINIC_ID)


def cid() -> int:
    """The current hospital's clinic id."""
    return _current.get()


def set_current(clinic_id: int) -> None:
    _current.set(clinic_id)


@contextmanager
def use(clinic_id: int) -> Iterator[None]:
    token = _current.set(clinic_id)
    try:
        yield
    finally:
        _current.reset(token)
