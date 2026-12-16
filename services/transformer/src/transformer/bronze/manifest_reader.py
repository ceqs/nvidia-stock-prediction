"""Final manifest discovery; nothing in this module writes to Bronze."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import hashlib
import json
from jsonschema import Draft202012Validator, FormatChecker
from transformer.errors import ProcessingError

SOURCES = ('huggingface', 'sec', 'nvidia')
FORMATS = {'huggingface': 'parquet', 'sec': 'json', 'nvidia': 'xml'}


def utc(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError()
        parsed = parsed.astimezone(timezone.utc)
        # BSON Date stores milliseconds; order at that same precision, never invent microsecond precedence.
        return parsed.replace(microsecond=(parsed.microsecond // 1000) * 1000)
    except (ValueError, TypeError, AttributeError):
        raise ProcessingError('INVALID_TIMESTAMP') from None


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_path(root, relative):
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ProcessingError('UNSAFE_PATH')
    part = PurePosixPath(relative)
    if part.is_absolute() or '..' in part.parts or relative.startswith('/'):
        raise ProcessingError('UNSAFE_PATH')
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ProcessingError('MISSING_OR_UNSAFE_FILE')
    return path


@dataclass
class Snapshot:
    source: str
    path: Path
    metadata_path: str
    metadata: dict
    observations: list[dict] = field(default_factory=list)

    @property
    def acquired_at(self):
        return utc(self.metadata['extracted_at'])

    def processing_id(self, version):
        return hashlib.sha256(json.dumps([self.source, self.metadata['sha256'], version], separators=(',', ':')).encode()).hexdigest()


@dataclass
class Discovery:
    snapshots: list[Snapshot] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    discovered_manifests: int = 0
    successful_references: int = 0
    historical_failed_results: int = 0


def validate_snapshot(root, result, metadata_validator):
    path = safe_path(root, result['file_path'])
    metadata_path = safe_path(root, result['metadata_path'])
    try:
        metadata = json.loads(metadata_path.read_text())
        metadata_validator.validate(metadata)
    except Exception:
        raise ProcessingError('INVALID_METADATA') from None
    if (metadata['source'] != result['source'] or metadata['file_path'] != result['file_path']
            or metadata['record_count'] != result['record_count']
            or metadata['source_format'] != FORMATS[result['source']]
            or path.suffix != '.' + FORMATS[result['source']]):
        raise ProcessingError('METADATA_REFERENCE_MISMATCH')
    if path.stat().st_size != metadata['file_size_bytes']:
        raise ProcessingError('SIZE_MISMATCH')
    if digest(path) != metadata['sha256']:
        raise ProcessingError('CHECKSUM_MISMATCH')
    utc(metadata['extracted_at'])
    return Snapshot(result['source'], path, result['metadata_path'], metadata)


def discover(root, contract_root, sources=None):
    root, contract_root = Path(root), Path(contract_root)
    sources = set(sources or SOURCES)
    out = Discovery()
    validators = [Draft202012Validator(json.loads((contract_root / name).read_text()), format_checker=FormatChecker()) for name in ['batch-manifest.schema.json', 'extraction-metadata.schema.json']]
    manifests = []
    for path in sorted((root / '_manifests').glob('*.json')):
        if path.name.startswith('.'):
            continue
        out.discovered_manifests += 1
        try:
            safe_path(root, path.relative_to(root).as_posix())
            data = json.loads(path.read_text())
            validators[0].validate(data)
            results = data['source_results']
            if sorted(r['source'] for r in results) != sorted(data['requested_sources']):
                raise ProcessingError('MANIFEST_SOURCE_MISMATCH')
            good = sum(r['status'] != 'FAILED' for r in results)
            expected = 'COMPLETED' if good == len(results) else ('PARTIAL' if good else 'FAILED')
            if data['status'] != expected or utc(data['started_at']) > utc(data['completed_at']):
                raise ProcessingError('MANIFEST_STATUS_MISMATCH')
            manifests.append((utc(data['completed_at']), data['batch_id'], path, data))
        except Exception:
            out.errors.append({'source': None, 'code': 'INVALID_MANIFEST'})
    unique = {}
    for observed_at, batch_id, path, data in sorted(manifests, key=lambda x: (x[0], x[1])):
        for result in data['source_results']:
            if result['source'] not in sources:
                continue
            if result['status'] == 'FAILED':
                out.historical_failed_results += 1
                continue
            out.successful_references += 1
            try:
                snapshot = validate_snapshot(root, result, validators[1])
                if snapshot.acquired_at > observed_at:
                    raise ProcessingError('SNAPSHOT_AFTER_OBSERVATION')
                identity = (snapshot.source, snapshot.metadata['sha256'])
                if identity in unique:
                    old = unique[identity]
                    if old.metadata != snapshot.metadata or old.metadata_path != snapshot.metadata_path:
                        raise ProcessingError('INCONSISTENT_SNAPSHOT_REFERENCES')
                    snapshot = old
                else:
                    unique[identity] = snapshot
                snapshot.observations.append({'batch_id': batch_id, 'observed_at': observed_at,
                    'path': path.relative_to(root).as_posix(), 'sha256': digest(path)})
            except ProcessingError as error:
                out.errors.append({'source': result['source'], 'code': error.code})
    out.snapshots = sorted(unique.values(), key=lambda s: (s.acquired_at, s.source, s.metadata['sha256']))
    return out
