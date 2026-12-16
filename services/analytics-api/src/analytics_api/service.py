"""Published-generation projections and descriptive aggregate queries."""
from collections import defaultdict
from datetime import datetime, timezone, date
import json
import math
import re
from statistics import mean
from analytics_api.schemas import MarketRow, Event, Reaction, Coverage, PipelineState, Execution

class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def utc(value):
    return value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value


def dto(model, row):
    return model.model_validate({k: utc(v) for k,v in row.items()}).model_dump()


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def market_summary(rows):
    def values(field): return [r[field] for r in rows if finite(r.get(field))]
    prices, volumes, returns = values('adjusted_close'), values('volume'), values('adjusted_return')
    first, last = (rows[0].get('adjusted_close'), rows[-1].get('adjusted_close')) if rows else (None, None)
    ratio = last / first - 1 if finite(first) and first > 0 and finite(last) else None
    if ratio is not None and not math.isfinite(ratio): ratio = None
    return {'sessions':len(rows), 'start':rows[0]['session'] if rows else None, 'end':rows[-1]['session'] if rows else None,
        'period_return':ratio, 'highest_price':max(values('high'), default=None), 'lowest_price':min(values('low'), default=None),
        'average_volume':mean(volumes) if volumes else None, 'best_daily_return':max(returns, default=None),
        'worst_daily_return':min(returns, default=None), 'positive_sessions':sum(v>0 for v in returns), 'negative_sessions':sum(v<0 for v in returns)}


def source_url(row):
    match = re.fullmatch(r'sec:(\d{10}):(\d{10}-\d{2}-\d{6})', row['event_id']) if row['event_source']=='sec' else None
    if not match: return None
    cik, accession = match.groups()
    return f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-", "")}/{accession}-index.html'


def reaction_projection(row):
    return dto(Reaction, {**row, 'source_url':source_url(row)})


def event_sort(rows):
    return sorted(rows, key=lambda x: (-utc(x['event_at']).timestamp(), x['event_source'], x['event_id'], x.get('window_id','')))


def events_from(rows):
    grouped = {}
    for row in event_sort(rows):
        key=(row['event_source'],row['event_id'])
        if key not in grouped:grouped[key]=dto(Event,{**row,'source_url':source_url(row),'windows':[]})
        grouped[key]['windows'].append(row['window_id'])
    for row in grouped.values():row['windows']=sorted(set(row['windows']),key=lambda x:int(x.removesuffix('D')))
    return event_sort(list(grouped.values()))


def filter_rows(rows, filters, market=False):
    result=[]
    start,end=filters.get('start'),filters.get('end')
    if start:start=str(start)
    if end:end=str(end)
    for row in rows:
        day=row.get('session' if market else 'anchor_session')
        if start and (day is None or day<start):continue
        if end and (day is None or day>end):continue
        if filters.get('source') and row.get('event_source')!=filters['source']:continue
        if filters.get('event_type') and (row.get('event_type') or '').strip().upper()!=filters['event_type'].strip().upper():continue
        if filters.get('window') and row.get('window_id')!=filters['window']:continue
        if filters.get('status') and row.get('status')!=filters['status']:continue
        if filters.get('event_id') and row.get('event_id')!=filters['event_id']:continue
        if filters.get('q'):
            haystack=' '.join(str(row.get(k) or '') for k in ['event_id','event_title','event_type','event_source']).casefold()
            if filters['q'].casefold() not in haystack:continue
        result.append(row)
    return result


def reaction_summary(rows):
    completed=[r for r in rows if r['status']=='READY' and finite(r.get('adjusted_return'))]
    ordered=sorted(completed,key=lambda r:(r['adjusted_return'],r['event_source'],r['event_id'],r['window_id']))
    grouped=defaultdict(list)
    for r in completed:grouped[r['event_source']].append(r['adjusted_return'])
    return {'total':len(rows),'completed_count':sum(r['status']=='READY' for r in rows),
        'pending_count':sum(r['status']=='PENDING_PRICES' for r in rows),
        'positive_count':sum(r['adjusted_return']>0 for r in completed),'negative_count':sum(r['adjusted_return']<0 for r in completed),
        'zero_count':sum(r['adjusted_return']==0 for r in completed),
        'mean_return':mean(r['adjusted_return'] for r in completed) if completed else None,
        'by_source':[{'source':source,'count':len(values),'mean_return':mean(values)} for source,values in sorted(grouped.items())],
        'best':list(reversed(ordered[-5:])), 'worst':ordered[:5]}

class AnalyticsService:
    def __init__(self, repository, generation_id=None, required=True):
        self.repository=repository
        self.state=repository.pipeline() or {}
        self.generation=self.state.get('active_gold_generation')
        if generation_id is not None and generation_id!=self.generation:
            raise ApiError(409,'GENERATION_CHANGED','The published generation changed. Refresh metadata and retry.')
        if required and not self.generation:raise ApiError(503,'GOLD_NOT_PUBLISHED','No published analytics generation is available.')
        self._market=None;self._reactions=None;self._build=None;self._build_loaded=False

    @property
    def market(self):
        if self._market is None:self._market=self.repository.market(self.generation) if self.generation else []
        return self._market

    @property
    def reactions(self):
        if self._reactions is None:self._reactions=event_sort([reaction_projection(r) for r in self.repository.reactions(self.generation)]) if self.generation else []
        return self._reactions

    @property
    def build(self):
        if not self._build_loaded:
            self._build=self.repository.build(self.generation) if self.generation else None
            self._build_loaded=True
        return self._build or {}

    def meta(self):
        warnings=['Source coverage is limited; publication time does not establish historical availability.']
        if self.state.get('silver_dirty') or self.state.get('recovery_execution_id'):warnings.append('Silver recovery is in progress; serving the previously published Gold generation.')
        if self.state.get('gold_refresh_pending'):warnings.append('Gold refresh is pending; serving published analytics.')
        if self.state.get('review_required'):warnings.append('Pipeline review is required; published analytics may be stale.')
        latest=self.market[-1]['session'] if self.market else None
        if latest and (datetime.now(timezone.utc).date()-date.fromisoformat(latest)).days>3:warnings.append('Market data is not current; filters use the latest available session.')
        published=self.market[0] if self.market else {}
        return {'generation_id':self.generation,'calculation_version':published.get('calculation_version',self.build.get('calculation_version')),
                'transformation_version':published.get('lineage',{}).get('transformation_version',self.build.get('transformation_version')),'latest_session':latest,
                'generated_at':datetime.now(timezone.utc),'warnings':warnings}

    def envelope(self, data, page=None, page_size=None):
        result={'data':data,'meta':self.meta()}
        if page is not None:
            count=len(data);result['data']=data[(page-1)*page_size:page*page_size]
            result['pagination']={'page':page,'page_size':page_size,'total':count,'total_pages':math.ceil(count/page_size)}
        return result

    def coverage(self):
        raw=self.market[-1].get('coverage',{}) if self.market else {}
        return {source:dto(Coverage,value) for source,value in raw.items()}

    def metadata(self):
        events=events_from(self.reactions);dates=sorted(r['anchor_session'] for r in events if r['anchor_session'])
        return self.envelope({'application_name':'NVDA Intelligence','symbol':'NVDA','company_name':'NVIDIA Corporation',
            'market_start':self.market[0]['session'] if self.market else None,'market_end':self.market[-1]['session'] if self.market else None,
            'event_start':dates[0] if dates else None,'event_end':dates[-1] if dates else None,
            'sources':sorted(set(r['event_source'] for r in events)),'event_types':sorted(set(r['event_type'] for r in events if r['event_type'])),
            'reaction_windows':['1D','3D','5D'],'coverage':self.coverage(),'csv_export_allowed':False})

    def overview(self, filters):
        market=filter_rows(self.market,filters,True);reactions=filter_rows(self.reactions,filters);events=events_from(reactions);rs=reaction_summary(reactions)
        return self.envelope({'latest':dto(MarketRow,self.market[-1]) if self.market else None,'market_summary':market_summary(market),
            'counts':{'market_sessions':len(market),'eligible_events':len(events),'reactions':len(reactions),'completed_reactions':rs['completed_count'],'pending_reactions':rs['pending_count']},
            'recent_announcements':[r for r in events if r['event_source']=='nvidia'][:5], 'recent_sec_events':[r for r in events if r['event_source']=='sec'][:5],
            'best_reactions':rs['best'],'worst_reactions':rs['worst'],'coverage':self.coverage()})

    def event(self, source, event_id):
        rows=[r for r in self.reactions if r['event_source']==source and r['event_id']==event_id]
        if not rows:raise ApiError(404,'NOT_FOUND','The event was not found in the published generation.')
        return self.envelope({**events_from(rows)[0],'reactions':sorted(rows,key=lambda x:int(x['window_id'].removesuffix('D')))})

    def executions(self, page, page_size):
        rows=[]
        for raw in self.repository.executions():
            start,end=utc(raw.get('started_at')),utc(raw.get('completed_at'))
            rows.append(dto(Execution,{**raw,'execution_id':str(raw['_id']),'duration_ms':(end-start).total_seconds()*1000 if start and end else None}))
        return self.envelope(rows,page,page_size)

    def metrics(self):
        ledgers=self.repository.processed(self.state.get('active_transformation_version'))
        latest={}
        for row in ledgers:
            source=row['source']
            if source not in latest or utc(row['source_extracted_at'])>utc(latest[source]['source_extracted_at']):latest[source]=row
        build=self.build
        summary={}
        try:summary=json.loads((build or {}).get('summary','{}'))
        except (ValueError,TypeError):pass
        if not isinstance(summary,dict):summary={}
        silver={'huggingface':summary.get('daily_count')}
        effective=summary.get('effective_event_counts',{})
        if not isinstance(effective,dict):effective={}
        for source in ['sec','nvidia']:
            count=effective.get(source)
            if isinstance(count,int) and count>=0:
                count+=sum(r.get('source')==source for r in summary.get('unmapped_events',[]) if isinstance(r,dict))
                silver[source]=count
            else:silver[source]=None
        coverage=self.coverage();sources=[]
        for source in ['huggingface','sec','nvidia']:
            ledger=latest.get(source,{})
            sources.append({'source':source,'bronze_records':ledger.get('record_count'),'silver_records':silver.get(source),
                'rejected_records':ledger.get('rejected_records'),'extracted_at':utc(ledger.get('source_extracted_at')),
                'coverage':coverage.get(source,{}).get('coverage','UNAVAILABLE')})
        def total(key):
            vals=[r[key] for r in sources]
            return sum(vals) if all(isinstance(v,int) and v>=0 for v in vals) else None
        bronze,silver_count=total('bronze_records'),total('silver_records')
        gold=len(self.market)+len(self.reactions) if self.generation else None
        rs=reaction_summary(self.reactions)
        return self.envelope({'bronze_records':bronze,'silver_records':silver_count,'gold_documents':gold,
            'record_reduction_ratio':1-gold/silver_count if gold is not None and silver_count else None,
            'unique_processed_snapshots':len({(r['source'],r['sha256']) for r in ledgers}),
            'completed_reactions':rs['completed_count'] if self.generation else None,'pending_reactions':rs['pending_count'] if self.generation else None,
            'sources':sources,'count_basis':'Bronze: latest completed snapshot per source in active transformation version. Silver: inputs recorded by the published Gold build. Gold: published generation documents.',
            'limitations':['Silver input counts describe the published generation, not a live Silver collection count.',
                'Record-count reduction is analytical cardinality, not physical storage reduction.',
                'Processing error details are not accessible to this read-only account. Source coverage is incomplete.']})
