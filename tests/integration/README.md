# Bronze acceptance tests

These offline integration tests exercise the production coordinator, source validation, filesystem storage and shared JSON schemas using small synthetic responses. They do not claim live provider validation. All data is written beneath pytest temporary directories, never the real Bronze tree.

Acceptance boundaries:

- A completed result references an unchanged byte-for-byte response and a sidecar whose size, checksum, record count, source identity and dates agree with independently computed expectations.
- Final manifests conform to contract 1.0, reference published files, and correctly represent complete, partial and failed runs.
- Repeated content produces UNCHANGED references and new execution history without duplicate snapshots; missing or corrupted existing files must not be reused.
- Invalid formats, HTML success responses, HTTP errors, timeouts, interrupted writes, and missing SEC identification never publish a successful snapshot.
- Retry delays are bounded and respect Retry-After; one failed source does not prevent independent work.
- Overlapping execution is rejected before network requests. Symlink/path escapes must not write outside Bronze.
- Live requests are not part of offline tests. Tests under tests/e2e are opt-in and require a built Docker image and daemon.

Run from the repository root:

```sh
uv run --project services/extractor --group dev pytest tests/integration -q
RUN_DOCKER_TESTS=1 uv run --project services/extractor --group dev pytest tests/e2e -q
```
