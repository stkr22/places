"""What a match is, in words: lookups find cities, stations and restaurants of the same name."""

import re

_ICON_SIZE = re.compile(r"_\d+$")
_LABELS = {
    # Cities come with a class for the size of their label on a map: place_6, place_capital_8.
    "place": "City",
    "place_capital": "City",
    "hamlet": "Village",
    "isolated_dwelling": "Village",
    "suburb": "District",
    "quarter": "District",
    "borough": "District",
    "neighbourhood": "District",
    "city_district": "District",
    # What Transitous says if it has no category.
    "None": "",
    # As a border around something, as opposed to a point.
    "administrative": "Region",
}
_AREAS = {"city", "town", "village", "municipality", "locality", "county", "state", "province", "region", "country"}
_RAIL = {"RAIL", "HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL", "REGIONAL_RAIL", "REGIONAL_FAST_RAIL"}
_CITY_RAIL = {"SUBURBAN", "SUBWAY", "METRO"}


def label(category: str) -> str:
    """Return a category of OpenStreetMap as people would say it: "fast_food_16" becomes "Fast food"."""
    category = _ICON_SIZE.sub("", category)
    if category.startswith("parking"):
        return "Parking"
    return _LABELS.get(category, category.replace("_", " ").capitalize())


def is_area(category: str) -> bool:
    """Tell whether it is a city, a district or a region, which has no street and no zip code of its own."""
    category = _ICON_SIZE.sub("", category)
    return category in _AREAS or bool(_LABELS.get(category))


def stop_label(modes: list[str]) -> str:
    """Return what kind of stop these means of transport use."""
    if "AIRPLANE" in modes:
        return "Airport"
    if _RAIL.union(_CITY_RAIL).intersection(modes):
        return "Station"
    return "Ferry stop" if modes == ["FERRY"] else "Stop"
