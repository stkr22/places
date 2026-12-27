"""Text comparison that ignores case and accents."""

import unicodedata


def fold(text: str) -> str:
    """Return the text in lower case, without accents and with single spaces."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def contains_all_words(haystack: str, query: str) -> bool:
    """Tell whether every word of the query occurs in the already folded haystack."""
    return all(word in haystack for word in fold(query).split())


def clean_list(values: list[str]) -> list[str]:
    """Trim entries, and drop empty ones and repetitions."""
    seen: dict[str, str] = {}
    for value in values:
        cleaned = " ".join(value.split())
        if cleaned:
            seen.setdefault(fold(cleaned), cleaned)
    return list(seen.values())


def clean_tags(tags: list[str]) -> list[str]:
    """Tags are lower case, so that "Italian" and "italian" are one."""
    return clean_list([tag.strip().lstrip("#").lower() for tag in tags])
