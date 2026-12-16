"""Immutable snapshots and final manifests on one filesystem."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import tempfile


class ConcurrentExecutionError(Exception):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BronzeStorage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def safe_path(self, relative: str) -> Path:
        if not isinstance(relative, str) or not relative or "\\" in relative:
            raise ValueError("Invalid Bronze relative path")
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts:
            raise ValueError("Invalid Bronze relative path")
        target = self.root.joinpath(*pure.parts)
        if not target.resolve().is_relative_to(self.root):
            raise ValueError("Bronze path escapes root")
        # Never traverse symlinks, even if they currently resolve inside root.
        current = self.root
        for part in pure.parts:
            current /= part
            if current.is_symlink():
                raise ValueError("Symlinks are not allowed in Bronze paths")
        return target

    @contextmanager
    def execution_lock(self):
        lock_path = self.safe_path(".extractor.lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ConcurrentExecutionError("Another extractor execution holds the Bronze lock") from None
            yield
        finally:
            os.close(fd)

    @contextmanager
    def temporary_file(self):
        directory = self.safe_path(".tmp")
        directory.mkdir(exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="download-", suffix=".tmp", dir=directory)
        os.close(fd)
        path = Path(name)
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def _sync_directory(path: Path):
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def publish_file(self, temporary: Path, relative: str) -> Path:
        destination = self.safe_path(relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.safe_path(relative)  # Recheck ancestors after creation.
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        # Hard-link publication is atomic and refuses to replace an existing path.
        os.link(temporary, destination)
        self._sync_directory(destination.parent)
        return destination

    def publish_json(self, document: dict, relative: str) -> Path:
        with self.temporary_file() as temporary:
            temporary.write_text(json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
            return self.publish_file(temporary, relative)

    def find_existing(self, source, digest: str):
        """Reuse only validated pairs referenced by a previously final manifest."""
        directory = self.safe_path("_manifests")
        if not directory.exists():
            return None
        for manifest_path in sorted(directory.glob("*.json"), reverse=True):
            try:
                self.safe_path(manifest_path.relative_to(self.root).as_posix())
                manifest = json.loads(manifest_path.read_bytes())
                if manifest.get("schema_version") != "1.0" or manifest.get("status") not in ("COMPLETED", "PARTIAL"):
                    continue
                for result in manifest["source_results"]:
                    if result.get("source") != source.name or result.get("status") not in ("COMPLETED", "UNCHANGED"):
                        continue
                    metadata_path = self.safe_path(result["metadata_path"])
                    metadata = json.loads(metadata_path.read_bytes())
                    if metadata.get("sha256") != digest:
                        continue
                    raw = self.safe_path(result["file_path"])
                    if not self._metadata_matches(metadata, source, result, raw):
                        continue
                    if sha256_file(raw) != digest:
                        continue
                    validation = source.validate(raw)
                    if (validation.record_count != metadata["record_count"] or validation.source_date_min != metadata["source_date_min"]
                            or validation.source_date_max != metadata["source_date_max"]):
                        continue
                    return metadata, result["metadata_path"]
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                continue
            except Exception:
                # Invalid source content is never reused. Do not expose its text.
                continue
        return None

    @staticmethod
    def _metadata_matches(meta, source, result, raw):
        required = {"schema_version", "batch_id", "source", "symbol", "source_format", "source_url", "extracted_at", "file_path", "file_size_bytes", "sha256", "http_status", "record_count", "source_date_min", "source_date_max", "extraction_duration_ms", "extractor_version", "status"}
        if not isinstance(meta, dict) or not required.issubset(meta) or set(meta) - required - {"validation"}:
            return False
        if "validation" in meta and not isinstance(meta["validation"], dict):
            return False
        if any(meta[key] is not None and not isinstance(meta[key], str) for key in ("source_date_min", "source_date_max")):
            return False
        if result.get("record_count") != meta["record_count"] or type(result.get("record_count")) is not int:
            return False
        if (meta["schema_version"] != "1.0" or meta["source"] != source.name or meta["source_url"] != source.url
                or meta["source_format"] != source.extension or meta["symbol"] != "NVDA" or meta["status"] != "COMPLETED"
                or meta["file_path"] != result["file_path"] or not meta["file_path"].startswith(source.name + "/")
                or result["metadata_path"] != meta["file_path"] + ".metadata.json"):
            return False
        for key in ("file_size_bytes", "http_status", "record_count", "extraction_duration_ms"):
            if type(meta[key]) is not int or meta[key] < 0:
                return False
        if not 200 <= meta["http_status"] < 300 or meta["file_size_bytes"] != raw.stat().st_size or not meta["file_size_bytes"]:
            return False
        if not isinstance(meta["batch_id"], str) or not meta["batch_id"] or not isinstance(meta["extractor_version"], str):
            return False
        if not isinstance(meta["extracted_at"], str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", meta["extracted_at"]):
            return False
        datetime.fromisoformat(meta["extracted_at"].replace("Z", "+00:00"))
        return True
