"""Request models: scan sessions."""
from typing import Literal

from pydantic import BaseModel


class ScanSessionIn(BaseModel):
    mode: Literal["raw", "slab", "deck"] = "raw"
