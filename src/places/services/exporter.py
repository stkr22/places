"""Export of everything that is stored, except the photo files."""

from typing import Any

from places.models.base import utcnow
from places.services.catalog import Catalog


def export_all(catalog: Catalog) -> dict[str, Any]:
    """Return all data in a readable form that doesn't depend on the database schema."""
    return {
        "exported_at": utcnow().isoformat(),
        "categories": [c.model_dump(mode="json") for c in catalog.categories],
        "places": [
            catalog.place_read(entry).model_dump(mode="json", exclude={"links", "open_now"})
            for entry in catalog.places.values()
        ],
        "collections": [
            {
                **collection.model_dump(mode="json"),
                "place_ids": [str(i) for i in catalog.collection_places.get(collection.id, [])],
            }
            for collection in catalog.collections
        ],
    }


def export_geojson(catalog: Catalog) -> dict[str, Any]:
    """Return the places as GeoJSON, which map programs and the travel-time server can read."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": str(entry.place.id),
                "geometry": {"type": "Point", "coordinates": [entry.place.lon, entry.place.lat]},
                "properties": {
                    "id": str(entry.place.id),
                    "name": entry.place.name,
                    "address": entry.place.address,
                    "category": entry.category.name,
                    "tags": entry.place.tags,
                    "rating": entry.rating_average,
                    "website": entry.place.website,
                },
            }
            for entry in catalog.places.values()
        ],
    }
