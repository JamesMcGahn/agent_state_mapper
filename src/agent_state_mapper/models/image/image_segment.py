from dataclasses import dataclass


@dataclass(frozen=True)
class ImageSegment:
    image: bytes
    offset_y: int
