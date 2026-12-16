"""Safe RSS inspection with explicit bounded-feed coverage diagnostics."""
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from defusedxml import ElementTree
from .base import ValidationError, ValidationResult


class NvidiaSource:
    name = "nvidia"
    url = "https://nvidianews.nvidia.com/cats/press_release.xml"
    extension = "xml"

    def validate(self, path: Path) -> ValidationResult:
        try:
            root = ElementTree.parse(path, forbid_dtd=True, forbid_entities=True, forbid_external=True).getroot()
            if root.tag != "rss" or root.get("version") != "2.0" or len(root.findall("channel")) != 1:
                raise ValidationError("Expected RSS 2.0 with one channel")
            items = root.find("channel").findall("item")
            missing = {key: 0 for key in ("title", "link", "guid", "pubDate")}
            dates = []
            invalid_dates = 0
            for item in items:
                for key in missing:
                    if not (item.findtext(key) or "").strip():
                        missing[key] += 1
                value = item.findtext("pubDate")
                if value:
                    try:
                        dt = parsedate_to_datetime(value)
                        if dt.tzinfo is None:
                            raise ValueError("Missing timezone")
                        dates.append(dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))
                    except (ValueError, TypeError, OverflowError):
                        invalid_dates += 1
            return ValidationResult(len(items), min(dates) if dates else None, max(dates) if dates else None,
                                    {"missing_fields": missing, "invalid_publication_dates": invalid_dates})
        except ValidationError:
            raise
        except Exception:
            raise ValidationError("Invalid or unsafe RSS/XML content") from None
