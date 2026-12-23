"""Failures while processing a document."""


class IngestionError(Exception):
    """A permanent problem with the document. `code` is stored and shown to users."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ClaimLostError(Exception):
    """The job was replaced or taken over; this run must not save anything."""
