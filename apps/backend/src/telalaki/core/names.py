"""Person-name validation shared by profiles (DOC-11 CS-05: 2-100 chars, Latin/Ethiopic)."""

import re

# Letters: Latin (incl. accented), Ethiopic; separators: space, apostrophe, hyphen, dot.
PERSON_NAME = re.compile(r"^[A-Za-zÀ-ɏሀ-፿][A-Za-zÀ-ɏሀ-፿ '\-.]{1,99}$")


def clean_person_name(value: str) -> str:
    collapsed = " ".join(value.split())
    if not PERSON_NAME.fullmatch(collapsed):
        raise ValueError("2-100 letters (Latin or Ethiopic), spaces, apostrophes, hyphens or dots")
    return collapsed
