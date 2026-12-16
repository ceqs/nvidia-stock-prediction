"""Environment configuration; SEC identity is validated per source, not globally."""
from dataclasses import dataclass
import math
import os
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    bronze_root: Path = Path("/data/bronze")
    sec_user_agent: str | None = None
    connect_timeout: float = 10
    read_timeout: float = 60
    max_retries: int = 3
    backoff_seconds: float = 1
    max_retry_delay: float = 120
    max_download_bytes: int = 268435456

    def __post_init__(self):
        for value in (self.connect_timeout, self.read_timeout, self.max_retry_delay):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Timeouts and maximum retry delay must be positive finite numbers")
        if not math.isfinite(self.backoff_seconds) or self.backoff_seconds < 0:
            raise ValueError("Backoff must be nonnegative and finite")
        if not 0 <= self.max_retries <= 10 or self.max_download_bytes <= 0:
            raise ValueError("Retries must be 0..10 and download limit must be positive")

    @classmethod
    def from_env(cls):
        return cls(
            bronze_root=Path(os.environ.get("BRONZE_ROOT", "/data/bronze")),
            sec_user_agent=os.environ.get("SEC_USER_AGENT") or None,
            connect_timeout=float(os.environ.get("HTTP_CONNECT_TIMEOUT", "10")),
            read_timeout=float(os.environ.get("HTTP_READ_TIMEOUT", "60")),
            max_retries=int(os.environ.get("HTTP_MAX_RETRIES", "3")),
            backoff_seconds=float(os.environ.get("HTTP_BACKOFF_SECONDS", "1")),
            max_retry_delay=float(os.environ.get("HTTP_MAX_RETRY_DELAY", "120")),
            max_download_bytes=int(os.environ.get("MAX_DOWNLOAD_BYTES", "268435456")),
        )
