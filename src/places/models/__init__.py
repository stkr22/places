"""Table models. Importing this package registers all tables on SQLModel.metadata."""

from places.models.auth_session import AuthKind, AuthSession
from places.models.category import Category
from places.models.collection import Collection, CollectionEntry
from places.models.photo import Photo
from places.models.place import Place
from places.models.user import User
from places.models.visit import Dish, Rating, Visit

__all__ = [
    "AuthKind",
    "AuthSession",
    "Category",
    "Collection",
    "CollectionEntry",
    "Dish",
    "Photo",
    "Place",
    "Rating",
    "User",
    "Visit",
]
