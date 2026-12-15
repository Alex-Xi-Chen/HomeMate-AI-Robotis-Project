"""Six-axis MoveIt 2 planning and contact-based MuJoCo manipulation."""

from typing import Protocol


class ManipulationError(RuntimeError):
    """The simulator could not verify a requested physical transition."""


class CupHandler(Protocol):
    def pickup(self) -> None: ...
    def place(self) -> None: ...
