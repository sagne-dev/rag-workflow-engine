"""Building blocks for the forms of actions."""

import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints

# Invisible characters that reorder text. An approver could be shown something else
# than what they approve.
_REORDERING = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")

_SHORT = 120
_LONG = 5000


class ActionForm(BaseModel):
    """Base for forms. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def _clean(value: object) -> object:
    return re.sub(r"\r\n?", "\n", value).strip() if isinstance(value, str) else value


def _refuse_hidden(value: str) -> str:
    if any(_is_hidden(character) for character in value if character not in "\n\t"):
        raise ValueError("Remove the invisible control characters.")
    return value


def _is_hidden(character: str) -> bool:
    return unicodedata.category(character) in ("Cc", "Cs") or character in _REORDERING


def _refuse_line_breaks(value: str) -> str:
    if len(value.splitlines()) > 1 or "\t" in value:
        raise ValueError("Use a single line.")
    return value


def tidy_text(value: str) -> str:
    """Remove what a form would refuse. For text that no person typed."""
    kept = (c for c in value if c in "\n\t" or not _is_hidden(c))
    return "".join(kept).strip()[:_LONG].strip()


def tidy_line(value: str) -> str:
    return " ".join(tidy_text(value).split())[:_SHORT].strip()


ShortText = Annotated[
    str,
    BeforeValidator(_clean),
    StringConstraints(min_length=3, max_length=_SHORT),
    AfterValidator(_refuse_hidden),
    AfterValidator(_refuse_line_breaks),
]
LongText = Annotated[
    str,
    BeforeValidator(_clean),
    StringConstraints(min_length=1, max_length=_LONG),
    AfterValidator(_refuse_hidden),
]
