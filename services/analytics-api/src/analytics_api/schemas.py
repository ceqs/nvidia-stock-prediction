"""Public response DTOs deliberately exclude raw paths, payloads and private errors."""
from datetime import datetime
from typing import Generic, TypeVar, Literal
from pydantic import BaseModel, Field, ConfigDict

class DTO(BaseModel):
    model_config = ConfigDict(extra='ignore', allow_inf_nan=False)

class Meta(DTO):
    generation_id: str | None
    calculation_version: str | None
    transformation_version: str | None
    latest_session: str | None
    generated_at: datetime
    warnings: list[str] = Field(default_factory=list)

T = TypeVar('T')
class Envelope(DTO, Generic[T]):
    data: T
    meta: Meta

class Pagination(DTO):
    page: int
    page_size: int
    total: int
    total_pages: int

class Page(Envelope[list[T]], Generic[T]):
    pagination: Pagination

class Coverage(DTO):
    coverage: str
    source_date_min: str | None = None
    source_date_max: str | None = None
    source_extracted_at: datetime | None = None
    latest_success_at: datetime | None = None

class EventCounts(DTO):
    observed_effective_count: int
    total_count: int | None = None
    coverage: str
    form_counts: dict[str, int] = Field(default_factory=dict)
    within_observed_range: bool | None = None
    coverage_reason: str | None = None

class MarketRow(DTO):
    session: str
    symbol: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    adjusted_close: float | None = None
    volume: int | None = None
    adjustment_provenance: str | None = None
    adjusted_return: float | None = None
    return5_adjusted: float | None = None
    return20_adjusted: float | None = None
    sma5_adjusted: float | None = None
    sma20_adjusted: float | None = None
    sma60_adjusted: float | None = None
    volatility20: float | None = None
    volume_change: float | None = None
    average_volume20: float | None = None
    intraday_range: float | None = None
    sec: EventCounts
    announcements: EventCounts

class MarketSummary(DTO):
    sessions: int
    start: str | None
    end: str | None
    period_return: float | None
    highest_price: float | None
    lowest_price: float | None
    average_volume: float | None
    best_daily_return: float | None
    worst_daily_return: float | None
    positive_sessions: int
    negative_sessions: int

class Event(DTO):
    event_source: str
    event_id: str
    event_type: str | None = None
    event_title: str | None = None
    event_at: datetime
    anchor_session: str | None = None
    timing_bucket: str
    source_modified_at: datetime | None = None
    source_url: str | None = None
    windows: list[str] = Field(default_factory=list)

class Reaction(Event):
    window_id: str
    base_session: str | None = None
    end_session: str | None = None
    base_adjusted_close: float | None = None
    end_adjusted_close: float | None = None
    adjusted_return: float | None = None
    status: str
    missing_reason: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    causal_attribution: Literal[False] = False

class EventDetail(Event):
    reactions: list[Reaction]

class ReactionSourceSummary(DTO):
    source: str
    count: int
    mean_return: float | None

class ReactionSummary(DTO):
    total: int
    completed_count: int
    pending_count: int
    positive_count: int
    negative_count: int
    zero_count: int
    mean_return: float | None
    by_source: list[ReactionSourceSummary]
    best: list[Reaction]
    worst: list[Reaction]

class Metadata(DTO):
    application_name: str
    symbol: str
    company_name: str
    market_start: str | None
    market_end: str | None
    event_start: str | None
    event_end: str | None
    sources: list[str]
    event_types: list[str]
    reaction_windows: list[str]
    coverage: dict[str, Coverage]
    csv_export_allowed: bool

class OverviewCounts(DTO):
    market_sessions: int
    eligible_events: int
    reactions: int
    completed_reactions: int
    pending_reactions: int

class Overview(DTO):
    latest: MarketRow | None
    market_summary: MarketSummary
    counts: OverviewCounts
    recent_announcements: list[Event]
    recent_sec_events: list[Event]
    best_reactions: list[Reaction]
    worst_reactions: list[Reaction]
    coverage: dict[str, Coverage]

class PipelineState(DTO):
    active_gold_generation: str | None = None
    active_silver_generation: str | None = None
    active_transformation_version: str | None = None
    active_calculation_version: str | None = None
    silver_dirty: bool | None = None
    gold_refresh_pending: bool | None = None
    recovery_execution_id: str | None = None
    review_required: bool | None = None
    silver_revision: int | None = None
    updated_at: datetime | None = None

class Execution(DTO):
    execution_id: str
    stage: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: float | None = None
    transformation_version: str | None = None
    calculation_version: str | None = None
    planned_count: int | None = None
    succeeded_count: int | None = None
    failed_count: int | None = None
    skipped_count: int | None = None

class SourceMetrics(DTO):
    source: str
    bronze_records: int | None
    silver_records: int | None
    rejected_records: int | None
    extracted_at: datetime | None
    coverage: str

class PipelineMetrics(DTO):
    bronze_records: int | None
    silver_records: int | None
    gold_documents: int | None
    record_reduction_ratio: float | None
    unique_processed_snapshots: int
    completed_reactions: int | None
    pending_reactions: int | None
    sources: list[SourceMetrics]
    count_basis: str
    limitations: list[str]

class ErrorBody(DTO):
    code: str
    message: str
    details: list[dict[str, str]] = Field(default_factory=list)

class ErrorResponse(DTO):
    error: ErrorBody

class Health(DTO):
    status: str
