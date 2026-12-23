"""Request and response shapes for search."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# PostgreSQL text cannot hold the NUL character.
QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]*$")
]


class SearchRequest(BaseModel):
    query: QuestionText
    limit: int = Field(8, ge=1, le=20)


class Passage(BaseModel):
    """A piece of a document, as found by a search."""

    model_config = ConfigDict(frozen=True)

    document_id: UUID
    filename: str
    page_number: int | None
    content: str


class SearchResponse(BaseModel):
    items: list[Passage]
