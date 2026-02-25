from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SectionNode:
    id: str
    title: str
    page: int
    level: int
    parent_id: Optional[str]
    kind: str
