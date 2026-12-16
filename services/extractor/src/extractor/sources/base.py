"""Source validation values and deliberately safe public error messages."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


class ExtractionError(Exception):
    def __init__(self, message: str, http_status: int | None = None):
        super().__init__(message)
        self.http_status = http_status


class ValidationError(ExtractionError):
    pass


@dataclass
class ValidationResult:
    record_count: int
    source_date_min: str | None = None
    source_date_max: str | None = None
    details: dict = field(default_factory=dict)


class Source(Protocol):
    name: str
    url: str
    extension: str

    def validate(self, path: Path) -> ValidationResult: ...
