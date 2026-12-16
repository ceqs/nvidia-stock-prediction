"""One-shot independent extraction, bounded HTTP retries and final publication."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import logging
import time
import uuid

import httpx

from extractor import __version__
from extractor.config import Settings
from extractor.sources.base import ExtractionError
from extractor.sources.huggingface import HuggingFaceSource
from extractor.sources.sec import SECSource, validate_sec_user_agent
from extractor.sources.nvidia import NvidiaSource
from extractor.storage.bronze_storage import BronzeStorage, sha256_file

LOGGER = logging.getLogger("extractor")
SOURCES = {source.name: source for source in (HuggingFaceSource(), SECSource(), NvidiaSource())}


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(dt):
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class ExtractionCoordinator:
    def __init__(self, settings: Settings, client: httpx.Client | None = None, sleep=time.sleep):
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
        self.settings = settings
        self.storage = BronzeStorage(settings.bronze_root)
        self.client = client
        self.sleep = sleep

    def run(self, sources=None) -> dict:
        requested = list(SOURCES) if sources is None else list(sources)
        if not requested or len(set(requested)) != len(requested) or any(s not in SOURCES for s in requested):
            raise ValueError("Invalid requested sources")
        with self.storage.execution_lock():
            started = utc_now()
            batch_id = str(uuid.uuid4())
            LOGGER.info("batch=%s started sources=%s", batch_id, ",".join(requested))
            if self.client is not None:
                results = [self._extract(SOURCES[name], batch_id, self.client) for name in requested]
            else:
                timeout = httpx.Timeout(self.settings.read_timeout, connect=self.settings.connect_timeout)
                with httpx.Client(timeout=timeout, verify=True, follow_redirects=False) as client:
                    results = [self._extract(SOURCES[name], batch_id, client) for name in requested]
            failures = sum(r["status"] == "FAILED" for r in results)
            status = "FAILED" if failures == len(results) else "PARTIAL" if failures else "COMPLETED"
            manifest = {"schema_version": "1.0", "batch_id": batch_id, "started_at": timestamp(started),
                        "completed_at": timestamp(utc_now()), "requested_sources": requested,
                        "source_results": results, "status": status}
            self.storage.publish_json(manifest, f"_manifests/{batch_id}.json")
            LOGGER.info("batch=%s status=%s manifest=_manifests/%s.json", batch_id, status, batch_id)
            return manifest

    def _extract(self, source, batch_id, client):
        start = time.monotonic()
        http_status = None
        downloaded_bytes = 0
        result = {"source": source.name, "status": "FAILED", "file_path": None, "metadata_path": None,
                  "record_count": None, "http_status": None, "error": None}
        try:
            headers = {"User-Agent": "nvidia-bronze-extractor/" + __version__, "Accept-Encoding": "identity"}
            if source.name == "sec":
                headers["User-Agent"] = validate_sec_user_agent(self.settings.sec_user_agent)
            extracted_at = utc_now()
            with self.storage.temporary_file() as temporary:
                http_status, downloaded_bytes, digest = self._download(source, client, headers, temporary)
                result["http_status"] = http_status
                if temporary.stat().st_size != downloaded_bytes or sha256_file(temporary) != digest:
                    raise ExtractionError("Downloaded file integrity verification failed", http_status)
                validation = source.validate(temporary)
                existing = self.storage.find_existing(source, digest)
                if existing:
                    metadata, metadata_relative = existing
                    status = "UNCHANGED"
                else:
                    relative = (f"{source.name}/year={extracted_at:%Y}/month={extracted_at:%m}/day={extracted_at:%d}/"
                                f"NVDA_{extracted_at:%Y%m%dT%H%M%SZ}_{batch_id}.{source.extension}")
                    metadata_relative = relative + ".metadata.json"
                    metadata = {"schema_version": "1.0", "batch_id": batch_id, "source": source.name,
                                "symbol": "NVDA", "source_format": source.extension, "source_url": source.url,
                                "extracted_at": timestamp(extracted_at), "file_path": relative,
                                "file_size_bytes": downloaded_bytes, "sha256": digest, "http_status": http_status,
                                "record_count": validation.record_count, "source_date_min": validation.source_date_min,
                                "source_date_max": validation.source_date_max,
                                "extraction_duration_ms": int((time.monotonic() - start) * 1000),
                                "extractor_version": __version__, "status": "COMPLETED", "validation": validation.details}
                    self.storage.publish_file(temporary, relative)
                    self.storage.publish_json(metadata, metadata_relative)
                    status = "COMPLETED"
                result.update(status=status, file_path=metadata["file_path"], metadata_path=metadata_relative,
                              record_count=metadata["record_count"])
        except ExtractionError as exc:
            result.update(error=str(exc), http_status=exc.http_status if exc.http_status is not None else http_status)
        except Exception:
            result.update(error="Source extraction failed due to an internal or filesystem error", http_status=http_status)
        LOGGER.info("batch=%s source=%s status=%s downloaded_bytes=%s record_count=%s output=%s duration_ms=%s error=%s",
                    batch_id, source.name, result["status"], downloaded_bytes, result["record_count"], result["file_path"],
                    int((time.monotonic() - start) * 1000), result["error"])
        return result

    def _download(self, source, client, headers, destination):
        last_status = None
        for attempt in range(self.settings.max_retries + 1):
            delay = min(self.settings.backoff_seconds * (2 ** attempt), self.settings.max_retry_delay)
            try:
                url = httpx.URL(source.url)
                for redirect in range(11):
                    if url.scheme != "https" or url.username or url.password:
                        raise ExtractionError("Unsafe download redirect rejected")
                    if source.name == "sec":
                        if url.host != "data.sec.gov":
                            raise ExtractionError("Cross-origin SEC redirect rejected")
                        self.sleep(0.2)
                    with client.stream("GET", url, headers=headers, follow_redirects=False,
                                       timeout=httpx.Timeout(self.settings.read_timeout, connect=self.settings.connect_timeout)) as response:
                        last_status = response.status_code
                        if response.status_code in (301, 302, 303, 307, 308):
                            if redirect == 10 or "location" not in response.headers:
                                raise ExtractionError("Invalid or excessive HTTP redirects", last_status)
                            url = url.join(response.headers["location"])
                            continue
                        if last_status in (408, 429, 500, 502, 503, 504):
                            if attempt == self.settings.max_retries:
                                raise ExtractionError("Transient HTTP error; retry limit exhausted", last_status)
                            retry_after = response.headers.get("retry-after")
                            if retry_after:
                                delay = max(delay, self._retry_after(retry_after))
                            break
                        if not 200 <= last_status < 300:
                            raise ExtractionError("HTTP request failed", last_status)
                        if response.headers.get("content-encoding", "identity").lower() not in ("", "identity"):
                            raise ExtractionError("Unexpected HTTP content encoding; original bytes not published", last_status)
                        length = response.headers.get("content-length")
                        if length and (not length.isdecimal() or int(length) > self.settings.max_download_bytes):
                            raise ExtractionError("Invalid or excessive Content-Length", last_status)
                        digest = hashlib.sha256()
                        count = 0
                        with destination.open("wb") as handle:
                            for chunk in response.iter_bytes(1024 * 1024):
                                count += len(chunk)
                                if count > self.settings.max_download_bytes:
                                    raise ExtractionError("Download exceeds configured byte limit", last_status)
                                handle.write(chunk)
                                digest.update(chunk)
                            handle.flush()
                        if count == 0 or (length and count != int(length)):
                            raise ExtractionError("Empty or truncated HTTP response", last_status)
                        return last_status, count, digest.hexdigest()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                if attempt == self.settings.max_retries:
                    raise ExtractionError("HTTP connection/read failure; retry limit exhausted", last_status) from None
            except httpx.HTTPError:
                raise ExtractionError("HTTP transport failure", last_status) from None
            if delay > self.settings.max_retry_delay:
                raise ExtractionError("Retry-After exceeds configured wait budget", last_status)
            self.sleep(delay)
        raise ExtractionError("HTTP retry limit exhausted", last_status)

    @staticmethod
    def _retry_after(value):
        try:
            seconds = float(value)
            if seconds != seconds or seconds == float("inf"):
                return float("inf")
            return max(0, seconds)
        except ValueError:
            try:
                dt = parsedate_to_datetime(value)
                if dt.tzinfo is None:
                    return 0
                return max(0, (dt - utc_now()).total_seconds())
            except (ValueError, TypeError, OverflowError):
                return 0
