"""Bounded, typed, read-only scheduler monitoring independent of MongoDB."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
import json
import os
import re
from pydantic import Field, field_validator
from zoneinfo import ZoneInfo
from analytics_api.schemas import DTO, Envelope


def clean_code(value):
    if value is None:
        return None
    return value if re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}', str(value)) else 'OPERATION_FAILED'


class TimedDTO(DTO):
    @field_validator('*', mode='after')
    @classmethod
    def utc_dates(cls, value):
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise ValueError('Timezone is required')
            return value.astimezone(timezone.utc)
        return value


class ScheduleJob(TimedDTO):
    id: Literal['huggingface', 'sec', 'nvidia', 'silver', 'gold']
    enabled: bool = False
    cron: str | None = Field(default=None, max_length=100)
    dependent_on: Literal['silver'] | None = None
    next_run_at: datetime | None = None
    last_started_at: datetime | None = None
    last_completed_at: datetime | None = None
    last_success_at: datetime | None = None
    duration_ms: float | None = None
    status: str = 'UNAVAILABLE'
    last_error: str | None = None
    consecutive_failures: int = Field(default=0, ge=0)
    latest_source_at: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}(?:T[0-9:.+Z-]+)?$')
    last_changed_at: datetime | None = None

    @field_validator('status')
    @classmethod
    def safe_status(cls, value): return clean_code(value) or 'UNAVAILABLE'

    @field_validator('last_error')
    @classmethod
    def sanitize(cls, value): return clean_code(value)


class ScheduleExecution(TimedDTO):
    execution_id: str = Field(max_length=128)
    trigger: Literal['startup', 'scheduled', 'retry']
    started_at: datetime
    completed_at: datetime | None = None
    status: str
    duration_ms: float | None = None
    sources: list[Literal['huggingface', 'sec', 'nvidia']] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    error_code: str | None = None

    @field_validator('status')
    @classmethod
    def safe_status(cls, value): return clean_code(value) or 'UNAVAILABLE'

    @field_validator('error_code')
    @classmethod
    def sanitize(cls, value): return clean_code(value)


class SchedulerStatus(TimedDTO):
    schema_version: Literal['1.0'] = '1.0'
    service: Literal['extractor', 'transformer']
    enabled: bool | None = None
    scheduler_running: bool = False
    timezone: str | None = Field(default=None, max_length=80)

    @field_validator('timezone')
    @classmethod
    def valid_zone(cls, value):
        if value is not None:
            try: ZoneInfo(value)
            except Exception: raise ValueError('Invalid timezone') from None
        return value

    heartbeat_at: datetime | None = None
    last_checked_at: datetime | None = None
    last_trigger: Literal['startup', 'scheduled', 'retry'] | None = None
    health: Literal['HEALTHY', 'STALE', 'UNAVAILABLE', 'DISABLED'] = 'UNAVAILABLE'
    status: str = 'UNAVAILABLE'
    pending_work: bool | None = None
    last_started_at: datetime | None = None
    last_completed_at: datetime | None = None
    last_success_at: datetime | None = None
    next_run_at: datetime | None = None
    duration_ms: float | None = None
    last_error: str | None = None
    consecutive_failures: int = Field(default=0, ge=0)
    jobs: list[ScheduleJob] = Field(default_factory=list, max_length=5)
    history: list[ScheduleExecution] = Field(default_factory=list, max_length=50)

    @field_validator('status')
    @classmethod
    def safe_status(cls, value): return clean_code(value) or 'UNAVAILABLE'

    @field_validator('last_error')
    @classmethod
    def sanitize(cls, value): return clean_code(value)


def read_status(service, root=None, now=None):
    fallback = SchedulerStatus(service=service)
    path = Path(root or os.getenv('SCHEDULER_STATUS_ROOT', '/data/scheduler-status')) / (service + '.json')
    try:
        if path.is_symlink() or path.stat().st_size > 1024 * 1024:
            return fallback
        with path.open('rb') as stream:
            raw = stream.read(1024 * 1024 + 1)
        status = SchedulerStatus.model_validate_json(raw)
        if status.service != service or status.heartbeat_at is None or status.heartbeat_at.tzinfo is None:
            return fallback
        age = ((now or datetime.now(timezone.utc)) - status.heartbeat_at).total_seconds()
        status.health = 'STALE' if age > 90 or age < -30 else ('DISABLED' if status.enabled is False and status.status == 'DISABLED' else ('HEALTHY' if status.scheduler_running else 'UNAVAILABLE'))
        return status
    except (OSError, ValueError, TypeError):
        return fallback


def register_routes(app):
    def envelope(data):
        return {'data': data, 'meta': {'generation_id': None, 'calculation_version': None,
            'transformation_version': None, 'latest_session': None,
            'generated_at': datetime.now(timezone.utc), 'warnings': []}}

    @app.get('/api/v1/pipeline/schedules', response_model=Envelope[list[SchedulerStatus]], tags=['Pipeline'])
    def schedules():
        return envelope([read_status(name) for name in ('extractor', 'transformer')])

    @app.get('/api/v1/pipeline/schedules/{service}', response_model=Envelope[SchedulerStatus], tags=['Pipeline'])
    def schedule(service: Literal['extractor', 'transformer']):
        return envelope(read_status(service))
