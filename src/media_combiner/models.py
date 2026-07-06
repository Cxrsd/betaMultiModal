from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MediaCandidate:
    url: str
    kind: str
    source: str
    tag: str | None = None
    attribute: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)
