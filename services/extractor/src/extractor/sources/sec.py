"""SEC main submissions only; no archive expansion or individual filings."""
from datetime import date
import json
from pathlib import Path
import re
from .base import ValidationError, ValidationResult, ExtractionError


def validate_sec_user_agent(value: str | None) -> str:
    message = "SEC_USER_AGENT requires a genuine organization/project name and contact email; placeholders are forbidden"
    if not value or len(value) > 256 or any(ord(c) < 32 or ord(c) > 126 for c in value):
        raise ExtractionError(message)
    match = re.fullmatch(r"\s*([A-Za-z0-9][A-Za-z0-9 ._/-]{1,100})\s+([A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\s*", value)
    if not match:
        raise ExtractionError(message)
    organization, local, domain = match.groups()
    tokens = (organization + " " + local + " " + domain).lower()
    if (any(word in tokens for word in ("placeholder", "your-email", "your_email", "yourname", "changeme", "sample company", "example", "replace", "your organization", "your project", "your company", "yourdomain", "your-domain"))
            or domain.lower().endswith((".invalid", ".test", ".localhost", ".example"))
            or local.startswith(".") or local.endswith(".") or ".." in local or len(local) > 64
            or len(domain) > 253
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) for label in domain.split("."))):
        raise ExtractionError(message)
    return value.strip()


class SECSource:
    name = "sec"
    url = "https://data.sec.gov/submissions/CIK0001045810.json"
    extension = "json"
    required_arrays = ("accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "act", "form", "fileNumber", "filmNumber", "items", "size", "isXBRL", "isInlineXBRL", "primaryDocument", "primaryDocDescription")

    def validate(self, path: Path) -> ValidationResult:
        try:
            data = json.loads(path.read_bytes())
            if not isinstance(data, dict) or isinstance(data.get("cik"), bool) or str(data.get("cik", "")).lstrip("0") != "1045810":
                raise ValidationError("SEC response does not identify NVIDIA CIK 0001045810")
            recent = data["filings"]["recent"]
            if not isinstance(recent, dict) or any(not isinstance(recent.get(k), list) for k in self.required_arrays):
                raise ValidationError("SEC filings.recent required arrays are missing")
            count = len(recent["accessionNumber"])
            if any(len(recent[k]) != count for k in self.required_arrays):
                raise ValidationError("SEC filing arrays have inconsistent lengths")
            dates = [date.fromisoformat(d).isoformat() for d in recent["filingDate"]]
            return ValidationResult(count, min(dates) if dates else None, max(dates) if dates else None,
                                    {"cik": "0001045810", "filing_arrays": list(self.required_arrays)})
        except ValidationError:
            raise
        except Exception:
            raise ValidationError("Invalid SEC submissions JSON structure") from None
