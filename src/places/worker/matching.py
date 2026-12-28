"""Deciding which entry at a provider is the place."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from places.schemas.provider import MatchCandidate
from places.services.text import fold

LINK_WITHIN_M = 100
SEARCH_WITHIN_M = 150
_SAME_NAME = 0.85
_SIMILAR_NAME = 0.55
# So close that an entry in another script is worth showing to a person.
_SAME_SPOT_M = 40
_MAX_CANDIDATES = 5
# Words that say what a place is, not which one: "Coffee" is no match for "Aozora Coffee".
_GENERIC = frozenset(
    {"bakery", "bar", "bistro", "brewery", "cafe", "coffee", "hotel", "kiosk", "market", "museum", "park", "pizzeria"}
    | {"pub", "restaurant", "shop", "temple"}
)


@dataclass(frozen=True)
class Entry:
    """An entry at a provider, reduced to what matching needs."""

    external_id: str
    # The main name first, then translations and other spellings.
    names: tuple[str, ...]
    detail: str
    distance_m: float

    def candidate(self) -> MatchCandidate:
        """Return the entry as a choice for a person."""
        others = [name for name in self.names[1:] if _is_latin(name)][:1] if not _is_latin(self.names[0]) else []
        detail = ", ".join(filter(None, (*others, self.detail)))
        return MatchCandidate(
            external_id=self.external_id, name=self.names[0], detail=detail, distance_m=round(self.distance_m)
        )


def choose(names: Sequence[str], entries: Iterable[Entry]) -> tuple[Entry | None, list[Entry]]:
    """Return the entry that surely is the place, or else those a person should choose from."""
    near = [
        (max(similarity(name, other) for name in names for other in entry.names), entry)
        for entry in entries
        if entry.names
    ]
    near = [(score, entry) for score, entry in near if entry.distance_m <= SEARCH_WITHIN_M]
    within = [(score, entry) for score, entry in near if entry.distance_m <= LINK_WITHIN_M]
    # The exact name wins over longer ones that contain it, such as the shops inside a market hall.
    for threshold in (1.0, _SAME_NAME):
        same = [entry for score, entry in within if score >= threshold]
        if len(same) == 1:
            return same[0], []
        if same:
            break
    doubtful = [
        (score, entry)
        for score, entry in near
        if score >= _SIMILAR_NAME or (entry.distance_m <= _SAME_SPOT_M and _other_script(names, entry))
    ]
    doubtful.sort(key=lambda found: (-found[0], found[1].distance_m))
    return None, [entry for _, entry in doubtful[:_MAX_CANDIDATES]]


def similarity(first: str, second: str) -> float:
    """Return how alike two names are, from 0 to 1."""
    a, b = _words(first), _words(second)
    if not a or not b:
        return 0
    if a.replace(" ", "") == b.replace(" ", ""):
        return 1
    ratio = SequenceMatcher(None, a, b).ratio()
    short, long = sorted((a, b), key=len)
    contained = f" {short} " in f" {long} " and not set(short.split()) <= _GENERIC
    return min(0.99, max(ratio, 0.9 if contained else 0))


def _words(name: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", fold(name)).split())


def _is_latin(name: str) -> bool:
    letters = [char for char in fold(name) if char.isalpha()]
    return not letters or sum(char.isascii() for char in letters) * 2 >= len(letters)


def _other_script(names: Sequence[str], entry: Entry) -> bool:
    """Tell whether the names can't be compared. If one could and didn't match, the entry is another place."""
    return all(_is_latin(other) != _is_latin(name) for name in names for other in entry.names)
