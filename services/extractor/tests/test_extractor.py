"""Synthetic offline unit tests; never use external network."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import hashlib
import json
from pathlib import Path

import duckdb
import httpx
import pytest

from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator
from extractor.sources.base import ExtractionError
from extractor.sources.sec import SECSource, validate_sec_user_agent
from extractor.sources.nvidia import NvidiaSource
from extractor.storage.bronze_storage import BronzeStorage, ConcurrentExecutionError

XML = b'<?xml version="1.0"?><rss version="2.0"><channel><title>NVIDIA</title><item><title>Fixture</title><link>https://fixture.invalid/item</link><guid>1</guid><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>'


@pytest.fixture
def settings(tmp_path):
    return Settings(bronze_root=tmp_path / "bronze", max_retries=0)


@pytest.fixture
def parquet(tmp_path):
    path = tmp_path / "fixture.parquet"
    with duckdb.connect(":memory:") as con:
        con.execute("CREATE TABLE fixture AS SELECT DATE '2020-01-02' AS date, 1.0 AS open, 2.0 AS high, 0.5 AS low, 1.5 AS close, 1.4 AS adj_close, 10 AS volume")
        con.execute("COPY fixture TO ? (FORMAT PARQUET)", [str(path)])
    return path.read_bytes()


def sec_bytes():
    recent = {key: [""] for key in SECSource.required_arrays}
    recent["filingDate"] = ["2026-01-02"]
    recent["accessionNumber"] = ["0000000000-26-000001"]
    return json.dumps({"cik": "0001045810", "filings": {"recent": recent}}, indent=3).encode()


def run(settings, payload=XML, source="nvidia", handler=None, sleep=lambda _: None):
    with httpx.Client(transport=httpx.MockTransport(handler or (lambda req: httpx.Response(200, content=payload)))) as client:
        return ExtractionCoordinator(settings, client=client, sleep=sleep).run([source])


@pytest.mark.parametrize("source", ["huggingface", "sec", "nvidia"])
def test_success_preserves_bytes(settings, parquet, monkeypatch, source):
    monkeypatch.setattr("extractor.services.extraction_coordinator.validate_sec_user_agent", lambda _: "Synthetic offline fixture")
    payload = {"huggingface": parquet, "sec": sec_bytes(), "nvidia": XML}[source]
    result = run(settings, payload, source)
    record = result["source_results"][0]
    assert result["status"] == "COMPLETED"
    assert record["record_count"] == 1
    raw = settings.bronze_root / record["file_path"]
    meta = json.loads((settings.bronze_root / record["metadata_path"]).read_bytes())
    assert raw.read_bytes() == payload
    assert meta["sha256"] == hashlib.sha256(payload).hexdigest()
    assert meta["file_size_bytes"] == len(payload)
    assert meta["source_date_min"] and meta["source_date_max"]
    assert list((settings.bronze_root / "_manifests").glob("*.json"))


@pytest.mark.parametrize("source", ["huggingface", "sec", "nvidia"])
@pytest.mark.parametrize("payload", [b"not a format", b"<html><body>Server error</body></html>"])
def test_invalid_content_never_published(settings, monkeypatch, source, payload):
    monkeypatch.setattr("extractor.services.extraction_coordinator.validate_sec_user_agent", lambda _: "Synthetic offline fixture")
    result = run(settings, payload, source)
    assert result["status"] == "FAILED"
    assert result["source_results"][0]["http_status"] == 200
    assert not (settings.bronze_root / source).exists()


def test_dedup_and_unchanged_history(settings):
    first, second = run(settings), run(settings)
    a, b = first["source_results"][0], second["source_results"][0]
    assert b["status"] == "UNCHANGED"
    assert a["file_path"] == b["file_path"] and a["metadata_path"] == b["metadata_path"]
    assert len(list(settings.bronze_root.rglob("*.xml"))) == 1
    assert len(list((settings.bronze_root / "_manifests").glob("*.json"))) == 2
    assert json.loads((settings.bronze_root / b["metadata_path"]).read_bytes())["batch_id"] == first["batch_id"]


def test_corrupted_prior_snapshot_is_not_reused_or_overwritten(settings):
    first = run(settings)["source_results"][0]
    old = settings.bronze_root / first["file_path"]
    old.write_bytes(b"corrupt")
    second = run(settings)["source_results"][0]
    assert second["status"] == "COMPLETED" and second["file_path"] != first["file_path"]
    assert old.read_bytes() == b"corrupt"


def test_bad_prior_metadata_not_reused(settings):
    first = run(settings)["source_results"][0]
    path = settings.bronze_root / first["metadata_path"]
    meta = json.loads(path.read_bytes()); meta["source_url"] = "https://bad.invalid"
    path.write_text(json.dumps(meta))
    assert run(settings)["source_results"][0]["status"] == "COMPLETED"


@pytest.mark.parametrize("status", [403, 404, 500])
def test_http_errors(settings, status):
    result = run(settings, handler=lambda _: httpx.Response(status, content=b"secret body"))
    assert result["status"] == "FAILED"
    assert result["source_results"][0]["http_status"] == status
    assert "secret" not in json.dumps(result)


def test_connection_timeout_retry(settings):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ConnectTimeout("signed-secret-url", request=request)
    result = run(replace(settings, max_retries=2), handler=handler)
    assert len(calls) == 3 and result["status"] == "FAILED"
    assert "signed-secret" not in json.dumps(result)


def test_retry_after_seconds(settings):
    calls, sleeps = [], []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "3"}) if len(calls) == 1 else httpx.Response(200, content=XML)
    result = run(replace(settings, max_retries=1), handler=handler, sleep=sleeps.append)
    assert result["status"] == "COMPLETED" and sleeps == [3]


def test_retry_after_date(settings):
    calls, sleeps = [], []
    def handler(request):
        calls.append(request)
        return httpx.Response(503, headers={"Retry-After": format_datetime(datetime.now(timezone.utc) + timedelta(seconds=10), usegmt=True)}) if len(calls) == 1 else httpx.Response(200, content=XML)
    assert run(replace(settings, max_retries=1), handler=handler, sleep=sleeps.append)["status"] == "COMPLETED"
    assert 8 <= sleeps[0] <= 10


def test_retry_after_exceeding_budget_does_not_retry_early(settings):
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(429, headers={"Retry-After": "999"})
    assert run(replace(settings, max_retries=2), handler=handler)["status"] == "FAILED"
    assert len(calls) == 1


def test_redirect_https_supported_and_http_rejected(settings):
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(302, headers={"location": "https://cdn.fixture.invalid/data"}) if len(calls) == 1 else httpx.Response(200, content=XML)
    assert run(settings, handler=handler)["status"] == "COMPLETED"
    assert len(calls) == 2
    calls.clear()
    def unsafe(req):
        calls.append(req)
        return httpx.Response(302, headers={"location": "http://unsafe.fixture.invalid"})
    assert run(settings, handler=unsafe)["status"] == "FAILED"
    assert len(calls) == 1


def test_missing_sec_identity_is_isolated(settings, parquet):
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(200, content=parquet if req.url.host == "huggingface.co" else XML)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = ExtractionCoordinator(settings, client=client).run()
    assert result["status"] == "PARTIAL"
    assert [r["status"] for r in result["source_results"]] == ["COMPLETED", "FAILED", "COMPLETED"]
    assert all(r.url.host != "data.sec.gov" for r in calls)


@pytest.mark.parametrize("identity", [None, "", "Project", "Project example@example.com", "Project user@domain.invalid", "Project user@domain.test", "Project\r\nuser@domain.org", "Your Organization contact@domain.org"])
def test_sec_invalid_identity(identity):
    with pytest.raises(ExtractionError):
        validate_sec_user_agent(identity)


def test_xxe_rejected(settings):
    payload = b'<!DOCTYPE rss [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><rss version="2.0"><channel><item><title>&xxe;</title></item></channel></rss>'
    assert run(settings, payload)["status"] == "FAILED"


def test_rss_field_diagnostics(tmp_path):
    path = tmp_path / "feed.xml"
    path.write_bytes(b'<rss version="2.0"><channel><item><pubDate>bad</pubDate></item></channel></rss>')
    result = NvidiaSource().validate(path)
    assert result.record_count == 1 and result.source_date_min is None
    assert result.details["invalid_publication_dates"] == 1
    assert result.details["missing_fields"]["guid"] == 1


def test_atomic_no_overwrite_and_lock(settings):
    storage = BronzeStorage(settings.bronze_root)
    with storage.execution_lock():
        with pytest.raises(ConcurrentExecutionError):
            with BronzeStorage(settings.bronze_root).execution_lock():
                pass
        storage.publish_json({"x": 1}, "_manifests/test.json")
        with pytest.raises(FileExistsError):
            storage.publish_json({"x": 2}, "_manifests/test.json")
        assert json.loads((settings.bronze_root / "_manifests/test.json").read_bytes()) == {"x": 1}
    with storage.execution_lock():
        pass


def test_partial_publication_failure_has_no_success_reference(settings, monkeypatch):
    original = BronzeStorage.publish_json
    def fail_metadata(self, doc, relative):
        if relative.endswith(".metadata.json"):
            raise OSError("secret filesystem details")
        return original(self, doc, relative)
    monkeypatch.setattr(BronzeStorage, "publish_json", fail_metadata)
    manifest = run(settings)
    assert manifest["status"] == "FAILED"
    assert manifest["source_results"][0]["file_path"] is None
    assert "secret filesystem" not in json.dumps(manifest)


def test_unsafe_paths(settings, tmp_path):
    storage = BronzeStorage(settings.bronze_root)
    for value in ("../escape", "/absolute", "a/../../escape", "a\\b"):
        with pytest.raises(ValueError):
            storage.safe_path(value)
    (settings.bronze_root / "linked").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        storage.safe_path("linked/escape")


def test_download_limit_and_compression(settings):
    assert run(replace(settings, max_download_bytes=2))["status"] == "FAILED"
    assert run(settings, handler=lambda req: httpx.Response(200, headers={"Content-Encoding": "gzip"}))["status"] == "FAILED"


def test_interrupt_no_final_manifest(settings):
    def handler(req):
        raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        run(settings, handler=handler)
    assert not list(settings.bronze_root.rglob("*.json"))
    assert not list((settings.bronze_root / ".tmp").glob("*"))
    assert run(settings)["status"] == "COMPLETED"


def test_persisted_download_checksum_verified(settings, monkeypatch):
    monkeypatch.setattr("extractor.services.extraction_coordinator.sha256_file", lambda _: "0" * 64)
    result = run(settings)
    assert result["status"] == "FAILED"
    assert not list(settings.bronze_root.rglob("*.xml"))
