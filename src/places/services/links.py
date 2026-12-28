"""Links to map apps, built on demand so that they never go stale."""

from urllib.parse import urlencode

from places.models import Place
from places.schemas.common import MapLinks


def map_links(place: Place) -> MapLinks:
    """Return links that open the place, or the way there, in Google Maps and Apple Maps."""
    coordinate = f"{place.lat:.6f},{place.lon:.6f}"
    # The name with the address finds the business with its reviews; bare coordinates only drop a pin.
    query = f"{place.name}, {place.address}" if place.address else coordinate
    google = {"api": "1", "query": place.name if place.google_place_id else query}
    directions = {"api": "1", "destination": place.name if place.google_place_id else coordinate}
    if place.google_place_id:
        google["query_place_id"] = place.google_place_id
        directions["destination_place_id"] = place.google_place_id
    pin = urlencode({"coordinate": coordinate, "name": place.name})
    return MapLinks(
        google=place.google_maps_url or f"https://www.google.com/maps/search/?{urlencode(google)}",
        google_directions=f"https://www.google.com/maps/dir/?{urlencode(directions)}",
        apple=place.apple_maps_url or f"https://maps.apple.com/place?{pin}",
        apple_directions=f"https://maps.apple.com/directions?{urlencode({'destination': coordinate})}",
    )
