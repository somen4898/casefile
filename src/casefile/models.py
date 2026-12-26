"""Types shared by every part."""

from typing import Literal

from pydantic import BaseModel

Side = Literal["front", "back", "left", "right"]


class Crash(BaseModel):
    """One real crash, seen from the insured car (V1)."""

    caseid: str
    year: int
    month: int
    make: str
    model: str
    model_year: str
    side: Side  # where V1 was hit; never shown to an agent
    summary: str
