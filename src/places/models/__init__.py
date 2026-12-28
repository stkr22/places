"""Table models. Importing this package registers all tables on SQLModel.metadata."""

from places.models.area import Area
from places.models.auth_session import AuthKind, AuthSession
from places.models.category import Category
from places.models.collection import Collection, CollectionEntry
from places.models.photo import Photo
from places.models.place import Place
from places.models.provider import MatchStatus, ProviderMatch, ProviderValue
from places.models.user import User
from places.models.visit import Dish, Rating, Visit

__all__ = [
    "Area",
    "AuthKind",
    "AuthSession",
    "Category",
    "Collection",
    "CollectionEntry",
    "Dish",
    "MatchStatus",
    "Photo",
    "Place",
    "ProviderMatch",
    "ProviderValue",
    "Rating",
    "User",
    "Visit",
]
