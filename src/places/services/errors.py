"""Errors that services raise; the REST API and the MCP tools translate them."""


class NotFoundError(Exception):
    """The record does not exist (any more)."""


class ConflictError(Exception):
    """The change contradicts what is stored. The message is meant for the user."""


class InvalidRequestError(ValueError):
    """The request cannot be fulfilled as asked. The message is meant for the user."""
