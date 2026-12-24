"""Expected failures in document handling."""

from http import HTTPStatus

from app.core.errors import AppError


class DocumentNotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "DOCUMENT_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("There is no document with this ID.")


class DocumentExistsError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "DOCUMENT_EXISTS"

    def __init__(self) -> None:
        super().__init__("Your organization already has this file.")


class DocumentBusyError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "DOCUMENT_BUSY"

    def __init__(self) -> None:
        super().__init__("This document is already being processed.")


class DocumentLimitError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "DOCUMENT_LIMIT_REACHED"

    def __init__(self) -> None:
        super().__init__("Your organization has reached its document limit.")


class StorageLimitError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "STORAGE_LIMIT_REACHED"

    def __init__(self) -> None:
        super().__init__("Your organization has no space left for this file.")


class FileMissingError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "FILE_MISSING"

    def __init__(self) -> None:
        super().__init__("Send one file in the form field `file`.")


class EmptyFileError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "FILE_EMPTY"

    def __init__(self) -> None:
        super().__init__("The file is empty.")


class FileTooLargeError(AppError):
    status_code = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    code = "FILE_TOO_LARGE"

    def __init__(self) -> None:
        super().__init__("The file is too large.")


class UnsupportedFileError(AppError):
    status_code = HTTPStatus.UNSUPPORTED_MEDIA_TYPE
    code = "FILE_TYPE_NOT_SUPPORTED"

    def __init__(self) -> None:
        super().__init__("Only PDF and UTF-8 text files (.pdf, .txt, .md) are supported.")
