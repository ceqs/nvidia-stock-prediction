"""Five-page financial presentation; all business data comes from the REST API."""
from datetime import date,timedelta
from html import escape
from urllib.parse import quote
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from nvda_dashboard.client import APIClient,APIError
from nvda_dashboard.config import Config
from nvda_dashboard.scheduling import render_scheduling
from nvda_dashboard.formatting import money,percent,magnitude_percent,number,compact,timestamp,preset_range
from nvda_dashboard.components import theme,header,cards,compact_stats,chart,price_chart,GREEN,BLUE

PAGES=['Overview','Market Analytics','Corporate Events','Market Reactions','Data Pipeline']

@st.cache_data(ttl=30,show_spinner=False,max_entries=256)
def cached_fetch(base_url,path,params,timeout):
    return APIClient(base_url,timeout).get(path,dict(params))

def fetch(path,params=None):
    config=Config.from_env();query=dict(params or {})
    if path!='metadata' and not path.startswith('pipeline/schedules') and st.session_state.get('generation_id'):
        query['generation_id']=st.session_state.generation_id
    return cached_fetch(config.api_base_url,path,tuple(sorted((k,v) for k,v in query.items() if v is not None)),config.timeout)

def list_all(path,params=None):
    rows=[]
    for page in range(1,51):
        payload=fetch(path,{**(params or {}),'page':page,'page_size':2000})
        rows.extend(payload['data']);pagination=payload.get('pagination',{})
        if page>=pagination.get('total_pages',1):return rows
    raise APIError('RESULT_TOO_LARGE','This selection is too large to display safely. Choose a narrower date range.')

def go_event(event):
    st.session_state.selected_event=(event['event_source'],event['event_id'])
    st.session_state.pending_navigation='Market Reactions'
    st.rerun()

def event_label(event):
    title=event.get('event_title') or event['event_id'].split(':')[-1]
    return f"{event.get('anchor_session','')} · {event['event_source'].upper()} · {title}"

def event_table(events):
    if not events:st.info('No eligible source events match this selection.');return
    frame=pd.DataFrame([{'Effective session':e.get('anchor_session'),'Source':e['event_source'].upper(),'Type':e.get('event_type'),
        'Title / filing reference':e.get('event_title') or e['event_id'].split(':')[-1],
        'Published / accepted (UTC)':timestamp(e.get('event_at'))} for e in events])
    st.dataframe(frame,hide_index=True,width='stretch')

def date_filters(metadata):
    earliest,latest=metadata.get('market_start'),metadata.get('market_end')
    if not earliest or not latest:return {}
    period=st.segmented_control('Period',['1M','3M','6M','YTD','1Y','3Y','ALL','Custom'],default='3M',key='period')
    start,end=preset_range(period or '3M',latest,earliest)
    if period=='Custom':
        selected=st.date_input('Custom range',value=(start,end),min_value=date.fromisoformat(earliest),max_value=date.fromisoformat(latest),key='custom_range')
        if len(selected)!=2:st.info('Choose both a start and end date.');st.stop()
        start,end=selected
    st.caption(f'{start:%d %b %Y} — {end:%d %b %Y} · Presets end at the latest available market session, not today.')
    return {'start':start.isoformat(),'end':end.isoformat()}

def event_filters(metadata,key):
    cols=st.columns([1,1,2])
    source=cols[0].selectbox('Source',['All sources',*metadata.get('sources',['sec','nvidia'])],key=key+'_source')
    kind=cols[1].selectbox('Event type',['All types',*metadata.get('event_types',[])],key=key+'_type')
    search=cols[2].text_input('Search events',placeholder='Title, filing reference or event type',key=key+'_search',max_chars=200)
    return {'source':None if source=='All sources' else source,'event_type':None if kind=='All types' else kind,'q':search or None}

def reaction_list(rows):
    if not rows:st.caption('No completed reactions in this selection.');return
    for row in rows[:3]:
        cols=st.columns([4,1])
        cols[0].write(row.get('event_title') or row['event_id'].split(':')[-1])
        cols[0].caption(f"{row.get('anchor_session')} · {row.get('event_source','').upper()} · {row.get('window_id')}")
        cols[1].markdown(f"**{percent(row.get('adjusted_return'))}**")

def overview(metadata,dates):
    data=fetch('overview',dates)['data'];latest=data.get('latest') or {};counts=data.get('counts') or {}
    cards([('Closing price',money(latest.get('close')),'Observed market close'),('Daily change',percent(latest.get('adjusted_return')),'Provider-adjusted close',latest.get('adjusted_return')),('Trading volume',compact(latest.get('volume')),'Shares traded'),('20-session volatility',magnitude_percent(latest.get('volatility20')),'Daily sample standard deviation')])
    compact_stats([('5-session return',percent(latest.get('return5_adjusted'))),('20-session return',percent(latest.get('return20_adjusted'))),('Sessions in selection',number(counts.get('market_sessions'))),('Eligible events in selection',number(counts.get('eligible_events')))])
    heading,controls=st.columns([2,3])
    heading.subheader('Price & activity')
    with controls:averages=st.multiselect('Adjusted moving averages',[5,20,60],default=[20],format_func=lambda x:f'SMA{x} · adjusted',key='overview_sma',label_visibility='collapsed')
    market=list_all('market/history',dates);events=list_all('events',dates)
    if market:price_chart(pd.DataFrame(market),averages=averages,events=events,height=390)
    else:st.info('No market sessions in this selection.')
    st.caption('Adjusted close and moving averages share the same price basis. Blue diamonds indicate eligible source events.')
    left,right=st.columns(2)
    for col,title,rows in [(left,'Recent announcements',data.get('recent_announcements',[])),(right,'Recent SEC events',data.get('recent_sec_events',[]))]:
        with col:
            st.subheader(title)
            if not rows:st.caption('No observed eligible events in this period.')
            for i,event in enumerate(rows[:3]):
                st.write(event.get('event_title') or event['event_id'].split(':')[-1]);st.caption(f"{event.get('anchor_session')} · {event.get('event_type')}")
                if st.button('Inspect reaction',key=f'{title}_{i}',width='content'):go_event(event)
    left,right=st.columns(2)
    with left:st.subheader('Strongest observed reactions');reaction_list(data.get('best_reactions',[]))
    with right:st.subheader('Weakest observed reactions');reaction_list(data.get('worst_reactions',[]))
    st.info('Event coverage is incomplete. An observed zero is not proof that no event occurred. Reactions are descriptive and do not establish causality.')

def market_page(metadata,dates):
    rows=list_all('market/history',dates);summary=fetch('market/summary',dates)['data']
    if not rows:st.info('No market sessions match this date range.');return
    frame=pd.DataFrame(rows)
    cards([('Period return',percent(summary.get('period_return')),'First to last adjusted close',summary.get('period_return')),('Highest price',money(summary.get('highest_price')),'Observed intraday high'),('Lowest price',money(summary.get('lowest_price')),'Observed intraday low'),('Average volume',compact(summary.get('average_volume')),'Selected sessions')])
    mode=st.radio('Price basis',['Observed OHLC','Adjusted close'],horizontal=True,key='market_mode')
    averages=st.multiselect('Moving averages · adjusted only',[5,20,60],default=[20,60],format_func=lambda x:f'SMA{x}',key='market_sma')
    price_chart(frame,mode='candlestick' if mode=='Observed OHLC' else 'line',averages=averages)
    if mode=='Observed OHLC' and averages:
        st.caption('Adjusted moving averages are shown separately below, never overlaid on observed OHLC.')
        fig=go.Figure(go.Scatter(x=frame.session,y=frame.adjusted_close,name='Adjusted close'))
        for period in averages:fig.add_trace(go.Scatter(x=frame.session,y=frame[f'sma{period}_adjusted'],name=f'SMA{period}'))
        chart(fig,280)
    left,right=st.columns(2)
    with left:
        st.subheader('Historical volatility');fig=px.line(frame,x='session',y='volatility20',labels={'session':'Session','volatility20':'20-session volatility'});fig.update_yaxes(tickformat='.1%');chart(fig,280)
    with right:
        st.subheader('Daily return distribution');fig=px.histogram(frame,x='adjusted_return',nbins=45,labels={'adjusted_return':'Adjusted daily return'});fig.update_xaxes(tickformat='.0%');chart(fig,280)
    cards([('Best session',percent(summary.get('best_daily_return')),'Adjusted daily return',summary.get('best_daily_return')),('Worst session',percent(summary.get('worst_daily_return')),'Adjusted daily return',summary.get('worst_daily_return')),('Positive sessions',number(summary.get('positive_sessions')),'Selected range'),('Negative sessions',number(summary.get('negative_sessions')),'Selected range')])
    st.subheader('Market history')
    fields=['session','open','high','low','close','adjusted_close','volume','adjusted_return','sma5_adjusted','sma20_adjusted','sma60_adjusted','volatility20']
    st.dataframe(frame.reindex(columns=fields),hide_index=True,width='stretch')
    st.caption('CSV export is unavailable until dataset redistribution permissions are confirmed. Undefined metrics remain null; table prices retain source precision.')

def events_page(metadata,dates):
    filters={**dates,**event_filters(metadata,'events')};events=list_all('events',filters)
    st.caption('Each eligible source event appears once, regardless of its reaction windows. This is not a list of all SEC filings.')
    if not events:st.info('No eligible events match these filters.');return
    frame=pd.DataFrame(events);frame['event_at']=pd.to_datetime(frame.event_at,utc=True)
    fig=px.scatter(frame,x='event_at',y='event_source',color='event_source',hover_data=['event_type','event_title','anchor_session'],labels={'event_at':'Original publication / acceptance','event_source':'Source'})
    fig.update_traces(marker_size=10);chart(fig,240)
    left,right=st.columns(2)
    with left:
        st.subheader('Source distribution');counts=frame.event_source.value_counts().rename_axis('Source').reset_index(name='Events');chart(px.bar(counts,x='Source',y='Events',color='Source'),240)
    with right:
        st.subheader('Eligible SEC forms');counts=frame[frame.event_source=='sec'].event_type.value_counts().rename_axis('Form').reset_index(name='Events')
        if len(counts):chart(px.bar(counts,x='Form',y='Events'),240)
        else:st.caption('No eligible SEC filings in this selection.')
    event_table(events)
    selected=st.selectbox('Inspect an event',range(len(events)),format_func=lambda i:event_label(events[i]),key='event_detail')
    event=events[selected];detail=fetch(f"events/{event['event_source']}/{quote(event['event_id'],safe='')}")['data']
    with st.container(border=True):
        st.subheader(detail.get('event_title') or detail['event_id'].split(':')[-1]);st.write(f"**{detail.get('event_type')}** · {timestamp(detail.get('event_at'))}")
        st.caption(f"Effective session: {detail.get('anchor_session')} · Timing: {detail.get('timing_bucket')} · Modified: {timestamp(detail.get('source_modified_at'))}")
        st.write('Available windows: '+', '.join(detail.get('windows',[])))
        if detail.get('source_url'):st.link_button('Original source',detail['source_url'])
        else:st.caption('Original source URL is not available in the published Gold record.')
        if st.button('Explore market reactions',key='event_to_reaction'):go_event(detail)

def reactions_page(metadata,dates):
    filters={**dates,**event_filters(metadata,'reactions')};events=list_all('events',filters)
    if not events:st.info('No eligible events match these filters.');return
    stored=st.session_state.get('selected_event');default=next((i for i,e in enumerate(events) if (e['event_source'],e['event_id'])==stored),0)
    selected=st.selectbox('Select a corporate event',range(len(events)),index=default,format_func=lambda i:event_label(events[i]),key='reaction_event')
    event=events[selected];detail=fetch(f"events/{event['event_source']}/{quote(event['event_id'],safe='')}")['data']
    st.subheader(detail.get('event_title') or detail['event_id'].split(':')[-1]);st.caption(f"{detail.get('event_type')} · {timestamp(detail.get('event_at'))} · Effective session {detail.get('anchor_session')}")
    reactions={r['window_id']:r for r in detail.get('reactions',[])}
    cards([(f'{w} Return',percent(reactions.get(w,{}).get('adjusted_return')),reactions.get(w,{}).get('status','Unavailable').replace('_',' '),reactions.get(w,{}).get('adjusted_return')) for w in ['1D','3D','5D']])
    reference=next(iter(reactions.values()),{});st.caption(f"Reference adjusted close: {money(reference.get('base_adjusted_close'))} · Session {reference.get('base_session','unavailable')}")
    anchor=detail.get('anchor_session')
    if anchor:
        center=date.fromisoformat(anchor);rows=list_all('market/history',{'start':(center-timedelta(days=20)).isoformat(),'end':(center+timedelta(days=20)).isoformat()})
        if rows:price_chart(pd.DataFrame(rows),marker=anchor)
    st.info('Observed reactions do not establish causality. Intraday events use the preceding session close, so their reactions include price movement before publication. Pending prices are unavailable, never 0%.')
    st.subheader('Compare observed reactions')
    window=st.radio('Reaction window',['1D','3D','5D'],horizontal=True,key='reaction_window')
    params={**filters,'window':window};summary=fetch('reactions/summary',params)['data'];rows=list_all('reactions',params)
    left,right=st.columns(2)
    with left:
        st.write('Average reaction by source');by=pd.DataFrame(summary.get('by_source',[]))
        if not by.empty:
            fig=px.bar(by,x='source',y='mean_return',color='source');fig.update_yaxes(tickformat='.1%');chart(fig,270)
    with right:
        st.write('Reaction distribution')
        ready=[r for r in rows if r.get('adjusted_return') is not None]
        if ready:
            fig=px.histogram(pd.DataFrame(ready),x='adjusted_return',nbins=30);fig.update_xaxes(tickformat='.0%');chart(fig,270)
        else:st.caption('No completed returns in this selection.')
    cards([('Positive',number(summary.get('positive_count')),'Completed reactions'),('Negative',number(summary.get('negative_count')),'Completed reactions'),('Completed',number(summary.get('completed_count')),'Available prices'),('Pending',number(summary.get('pending_count')),'Future prices unavailable')])
    left,right=st.columns(2)
    with left:st.subheader('Best observed');reaction_list(summary.get('best',[]))
    with right:st.subheader('Worst observed');reaction_list(summary.get('worst',[]))

def pipeline_analytics():
    state=fetch('pipeline/status')['data'];metrics=fetch('pipeline/metrics')['data'];executions=list_all('pipeline/executions')
    cards([('BRONZE',number(metrics.get('bronze_records')),'Original source records'),('SILVER',number(metrics.get('silver_records')),'Published-generation input records'),('GOLD',number(metrics.get('gold_documents')),'Active analytical documents')])
    st.caption('Original files → normalized business documents → published analytical generation. Counts compare analytical rows, not storage bytes.')
    cols=st.columns(4)
    for c,label,value in zip(cols,['Processed snapshots','Analytical count reduction','Completed reactions','Pending reactions'],[number(metrics.get('unique_processed_snapshots')),percent(metrics.get('record_reduction_ratio')),number(metrics.get('completed_reactions')),number(metrics.get('pending_reactions'))]):c.metric(label,value)
    readiness='Recovery in progress' if state.get('recovery_execution_id') or state.get('silver_dirty') else 'Review required' if state.get('review_required') else 'Gold refresh pending' if state.get('gold_refresh_pending') else 'Published and ready' if state.get('active_gold_generation') else 'Awaiting first Gold publication'
    st.success(readiness) if readiness=='Published and ready' else st.warning(readiness)
    st.caption(str(metrics.get('count_basis','Counts are derived from authorized operational reporting.')))
    left,right=st.columns(2)
    with left:
        st.subheader('Layer record counts');chart(go.Figure(go.Bar(x=['Bronze','Silver','Gold'],y=[metrics.get('bronze_records'),metrics.get('silver_records'),metrics.get('gold_documents')],marker_color=['#64748B',BLUE,GREEN])),270)
    with right:
        st.subheader('Source records');sources=pd.DataFrame(metrics.get('sources',[]))
        if not sources.empty:chart(px.bar(sources,x='source',y='bronze_records',color='source'),270)
    st.subheader('Source freshness & coverage')
    if not sources.empty:st.dataframe(sources,hide_index=True,width='stretch')
    with st.container(border=True):
        st.write('**Published Gold generation**');st.code(state.get('active_gold_generation') or 'No published generation',language=None)
        cols=st.columns(3);cols[0].write(f"Transformation: **{state.get('active_transformation_version') or 'Unavailable'}**");cols[1].write(f"Calculation: **{state.get('active_calculation_version') or 'Unavailable'}**");cols[2].write(f"State updated: {timestamp(state.get('updated_at'))}")
    st.subheader('ETL execution history')
    if executions:st.dataframe(pd.DataFrame(executions),hide_index=True,width='stretch')
    else:st.info('No execution records are available.')
    for limitation in metrics.get('limitations',[]):st.caption(str(limitation))
    st.caption('No ETL start, delete or reprocess controls are exposed. Missing or incomplete coverage is not equivalent to zero events.')

@st.fragment(run_every=30)
def pipeline_page():
    st.subheader('Automatic ETL Scheduling')
    st.caption('Monitoring refreshes every 30 seconds while this page is active. Refresh data reloads REST information; it never starts extraction or transformation.')
    st.caption('External Sources → Bronze → Silver → Gold → API → Dashboard')
    try:
        # Operational data is independent of MongoDB and the published generation.
        config = Config.from_env()
        with st.spinner('Refreshing scheduling information…'):
            statuses = APIClient(config.api_base_url, config.timeout).get('pipeline/schedules')['data']
        render_scheduling(statuses)
    except APIError as error:
        st.warning(error.message)
        render_scheduling([])
    except (KeyError, TypeError, ValueError, AttributeError):
        st.warning('Scheduling information could not be displayed safely. Monitoring will retry.')
    st.divider()
    try:
        envelope = fetch('metadata')
        st.session_state.generation_id = envelope['meta'].get('generation_id')
        pipeline_analytics()
    except APIError as error:
        if error.code == 'GENERATION_CHANGED':
            cached_fetch.clear()
            st.session_state.pop('generation_id', None)
        st.warning('Published pipeline information is unavailable. Scheduling monitoring continues independently and retries automatically.')
    except (KeyError, TypeError, ValueError, AttributeError):
        st.warning('Published pipeline information could not be displayed safely.')


def main():
    st.set_page_config(page_title='NVDA Intelligence',page_icon=None,layout='wide',initial_sidebar_state='expanded')
    theme()
    if st.session_state.get('pending_navigation'):st.session_state.navigation=st.session_state.pop('pending_navigation');st.session_state.pop('reaction_event',None)
    with st.sidebar:
        st.markdown('<div class="nvda-brand">NVDA Intelligence</div><div class="nvda-subtitle">Market & Corporate Event Analytics</div>',unsafe_allow_html=True)
        page=st.radio('Workspace',PAGES,key='navigation',label_visibility='collapsed')
        st.divider()
        if st.button('Refresh data',width='stretch'):cached_fetch.clear();st.session_state.pop('generation_id',None);st.session_state.pop('generation_retry',None);st.rerun()
    if page == 'Data Pipeline':
        header('Data Pipeline', 'Automatic Medallion pipeline and published analytical state.')
        pipeline_page()
        return
    try:
        with st.spinner('Connecting to analytics…'):
            envelope=fetch('metadata');metadata=envelope['data'];st.session_state.generation_id=envelope['meta'].get('generation_id')
        with st.sidebar:
            st.markdown('<span class="nvda-pill">API CONNECTED</span>',unsafe_allow_html=True)
            st.caption('AVAILABLE MARKET COVERAGE');st.write(f"{metadata.get('market_start') or 'Unavailable'}\n\n{metadata.get('market_end') or 'Unavailable'}")
            st.caption('LATEST MARKET SESSION');st.write(metadata.get('market_end') or 'Unavailable')
            if metadata.get('market_end'):
                age=(date.today()-date.fromisoformat(metadata['market_end'])).days
                st.caption(f'Snapshot ends {max(age,0)} calendar days before today.' if age>=0 else 'Snapshot includes future-dated source records; review source provenance.')
            st.caption('Manual refresh · 30-second data cache')
        for warning in envelope['meta'].get('warnings',[]):
            if any(term in warning.lower() for term in ('dirty','recovery','pending','unavailable','review required','stale')):st.warning(warning)
        if not st.session_state.generation_id and page!='Data Pipeline':st.info('No Gold generation is published. Review Data Pipeline for readiness.');return
        subtitles={
            'Overview':f"NVIDIA Corporation · NASDAQ: NVDA · Latest session {metadata.get('market_end','unavailable')}",
            'Market Analytics':'Observed prices and provider-adjusted indicators, with explicit price bases.',
            'Corporate Events':'Reaction-eligible announcements and SEC 8-K, 10-K and 10-Q filings, including amendments.',
            'Market Reactions':'Adjusted close-to-close performance around eligible corporate source events.',
            'Data Pipeline':'The manual Medallion pipeline and published analytical state.'}
        header('Market overview' if page=='Overview' else page,subtitles[page])
        dates=date_filters(metadata) if page!='Data Pipeline' else {}
        with st.spinner('Loading published analytics…'):
            if page=='Overview':overview(metadata,dates)
            elif page=='Market Analytics':market_page(metadata,dates)
            elif page=='Corporate Events':events_page(metadata,dates)
            elif page=='Market Reactions':reactions_page(metadata,dates)
            else:pipeline_page()
        st.session_state.pop('generation_retry',None)
        for warning in envelope['meta'].get('warnings',[]):
            if not any(term in warning.lower() for term in ('dirty','recovery','pending','unavailable','review required','stale')):st.caption(warning)
        st.caption('NVDA Intelligence · Descriptive analytics · Source coverage is limited · No investment predictions')
    except APIError as error:
        if error.code=='GENERATION_CHANGED' and not st.session_state.get('generation_retry'):
            st.session_state.generation_retry=True;cached_fetch.clear();st.session_state.pop('generation_id',None);st.rerun()
        st.error(error.message)
        st.caption('Use Refresh data to retry.')
        with st.sidebar:st.warning('API attention required')

    except (KeyError,TypeError,ValueError,AttributeError):
        st.error('The API response could not be displayed safely. Refresh or check the API contract.')
        st.caption('No substitute financial values are shown.')
