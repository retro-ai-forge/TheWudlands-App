"""Story genres: the curated list (data/story-genres.json), in groups.

A story names 1 to 5 of them in its $meta_genres (the backend/story_rules package); other
words are refused, "other" is the catch-all. The Create page reads the same file for
its "Story Tags" (app/create/StoryTags.tsx), the Library for what a genre on a
cover's back stands for (app/library/StoryMarks.tsx).
"""

import json
from pathlib import Path

_DATA = json.loads(
    (Path(__file__).resolve().parent / "data" / "story-genres.json").read_text(encoding="utf-8")
)

# [{"title": ..., "genres": [{"id", "color", "desc"}, ...]}, ...] in the order shown.
CATEGORIES: list = _DATA["categories"]

GENRE_IDS: frozenset = frozenset(g["id"] for c in CATEGORIES for g in c["genres"])


def is_genre(tag) -> bool:
    """Whether a story tag is one of the curated genres, in any letter case."""
    return str(tag).strip().lower() in GENRE_IDS
