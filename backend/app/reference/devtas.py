"""The Vastu wheel: the 45 positions (Devtas) of the main-door chart, as given on the owner's sheet and wheel.

Reference only: nothing here is stored. Outer positions are the 32 entrance padas, found in the catalog by
their zone code (E2). Inner positions are the 13 Devtas around Brahma and are found by name. Bearings run
clockwise from North; the 32 padas are 11.25 degrees each, two to each of the 16 compass directions.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    key: str            # zone code for the outer padas, the catalog spelling of the name for the inner ones
    name: str
    ring: str           # centre, inner or outer
    direction: str
    start: float        # bearing the position begins at, clockwise from North
    end: float
    code: str | None = None


# (code, name, direction) in the order they run clockwise from North: N5 sits just past 0 degrees.
_OUTER = [
    ("N5", "Soma", "North"), ("N6", "Bhujag", "North of North East"), ("N7", "Aditi", "North of North East"),
    ("N8", "Diti", "North East"), ("E1", "Shikhi", "North East"), ("E2", "Parjanya", "East of North East"),
    ("E3", "Jayanta", "East of North East"), ("E4", "Mahendra", "East"), ("E5", "Surya", "East"),
    ("E6", "Satya", "East of South East"), ("E7", "Bhrisha", "East of South East"), ("E8", "Akash", "South East"),
    ("S1", "Anil", "South East"), ("S2", "Poosha", "South of South East"), ("S3", "Vitatha", "South of South East"),
    ("S4", "Grihrakshita", "South"), ("S5", "Yama", "South"), ("S6", "Gandharva", "South of South West"),
    ("S7", "Bhringraj", "South of South West"), ("S8", "Mrigha", "South West"), ("W1", "Pitra", "South West"),
    ("W2", "Dwarik", "West of South West"), ("W3", "Sugreev", "West of South West"), ("W4", "Pushpdant", "West"),
    ("W5", "Varun", "West"), ("W6", "Asur", "West of North West"), ("W7", "Shosha", "West of North West"),
    ("W8", "Papyakshama", "North West"), ("N1", "Roga", "North West"), ("N2", "Naga", "North of North West"),
    ("N3", "Mukhya", "North of North West"), ("N4", "Bhallat", "North"),
]

# (catalog spelling, name, direction, start, end): Brahma at the centre, the four around him on the cardinal
# directions, and two Devtas at each corner.
_INNER = [
    ("BHUDHAR", "Bhudhar", "North", 337.5, 22.5), ("AAPAHA", "Aapaha", "North East", 22.5, 45),
    ("AAPAHAVATSA", "Aapahavatsa", "North East", 45, 67.5), ("AARYAMA", "Aryama", "East", 67.5, 112.5),
    ("SAVITA", "Savita", "South East", 112.5, 135), ("SAVITRA", "Savitra", "South East", 135, 157.5),
    ("VIVASWAN", "Vivaswan", "South", 157.5, 202.5), ("INDRA", "Indra", "South West", 202.5, 225),
    ("JAYA", "Jaya", "South West", 225, 247.5), ("MITRA", "Mitra", "West", 247.5, 292.5),
    ("RUDRA", "Rudra", "North West", 292.5, 315), ("RAJYAKSHMA", "Rajyakshma", "North West", 315, 337.5),
]

POSITIONS: list[Position] = (
    [Position("BRAHMA", "Brahma", "centre", "Centre", 0, 360)]
    + [Position(key, name, "inner", direction, start, end) for key, name, direction, start, end in _INNER]
    + [Position(code, name, "outer", direction, i * 11.25, (i + 1) * 11.25, code)
       for i, (code, name, direction) in enumerate(_OUTER)]
)
