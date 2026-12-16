"""Read-only HTTP routes, typed responses and sanitized failures."""
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal
from fastapi import FastAPI, Depends, Query, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from pymongo.errors import PyMongoError
from analytics_api.config import Settings
from analytics_api.repository import MongoRepository
from analytics_api.service import AnalyticsService, ApiError, dto, filter_rows, events_from, market_summary, reaction_summary
from analytics_api.schemas import *


def filters(start: date | None=None, end: date | None=None,
    source: Literal['sec','nvidia'] | None=None, event_type: Annotated[str | None,Query(max_length=40)]=None,
    q: Annotated[str | None,Query(max_length=200)]=None,
    window: Literal['1D','3D','5D'] | None=None,
    status: Literal['READY','PENDING_PRICES','MISSING_REFERENCE','INVALID_SOURCE','UNMAPPABLE','QUALITY_BLOCKED'] | None=None,
    event_id: Annotated[str | None,Query(max_length=256)]=None):
    if start and end and start>end:raise ApiError(422,'INVALID_REQUEST','start must be on or before end.')
    return dict(start=start,end=end,source=source,event_type=event_type,q=q,window=window,status=status,event_id=event_id)


def page_params(page: Annotated[int,Query(ge=1)]=1,page_size: Annotated[int,Query(ge=1,le=2000)]=100):return page,page_size


def create_app(repository=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.repository=repository if repository is not None else MongoRepository(Settings.from_env())
        yield
        if repository is None:app.state.repository.close()
    app=FastAPI(title='NVDA Intelligence Analytics API',version='1.0.0',lifespan=lifespan,
        description='Read-only published Gold analytics. Ratios are unrounded; pending results are null. No causal inference.',
        responses={404:{'model':ErrorResponse},409:{'model':ErrorResponse},422:{'model':ErrorResponse},503:{'model':ErrorResponse}})
    @app.middleware('http')
    async def sanitized_boundary(request, call_next):
        # Catch unexpected failures before Starlette's server-error middleware can
        # re-raise raw exceptions into Uvicorn logs. No error repr or traceback.
        try:
            return await call_next(request)
        except Exception:
            return JSONResponse(status_code=500,content={'error':{'code':'INTERNAL_ERROR','message':'The request could not be completed.','details':[]}})
    @app.exception_handler(HTTPException)
    async def http_error(request,error):
        code='NOT_FOUND' if error.status_code==404 else 'METHOD_NOT_ALLOWED' if error.status_code==405 else 'HTTP_ERROR'
        return JSONResponse(status_code=error.status_code,content={'error':{'code':code,'message':'The requested resource or method is unavailable.','details':[]}})
    # Injectable repository also supports HTTP clients not running lifespan in isolated tests.
    if repository is not None:app.state.repository=repository
    def service(request:Request,generation_id:Annotated[str|None,Query(max_length=128)]=None):
        return AnalyticsService(request.app.state.repository,generation_id)
    def operational(request:Request,generation_id:Annotated[str|None,Query(max_length=128)]=None):
        return AnalyticsService(request.app.state.repository,generation_id,required=False)
    @app.exception_handler(ApiError)
    async def known(request,error):return JSONResponse(status_code=error.status,content={'error':{'code':error.code,'message':error.message,'details':[]}})
    @app.exception_handler(RequestValidationError)
    async def invalid(request,error):
        return JSONResponse(status_code=422,content={'error':{'code':'INVALID_REQUEST','message':'Request parameters are invalid.',
            'details':[{'field':'.'.join(map(str,e['loc'])),'message':e['type']} for e in error.errors()]}})
    @app.exception_handler(PyMongoError)
    async def database(request,error):return JSONResponse(status_code=503,content={'error':{'code':'DATABASE_UNAVAILABLE','message':'Analytics storage is temporarily unavailable.','details':[]}})
    @app.exception_handler(ResponseValidationError)
    async def response_invalid(request,error):return JSONResponse(status_code=503,content={'error':{'code':'DATA_UNAVAILABLE','message':'Published analytics could not be represented safely.','details':[]}})
    @app.exception_handler(Exception)
    async def unexpected(request,error):return JSONResponse(status_code=500,content={'error':{'code':'INTERNAL_ERROR','message':'The request could not be completed.','details':[]}})
    @app.get('/health',response_model=Health,tags=['Health'])
    def health():return {'status':'ok'}
    @app.get('/ready',response_model=Health,tags=['Health'])
    def ready(request:Request):
        repo=request.app.state.repository;repo.ping();snapshot=AnalyticsService(repo)
        if not snapshot.market:raise ApiError(503,'GOLD_NOT_PUBLISHED','Published market analytics are unavailable.')
        return {'status':'ready'}
    @app.get('/api/v1/metadata',response_model=Envelope[Metadata],tags=['Overview'])
    def metadata(s:AnalyticsService=Depends(operational)):return s.metadata()
    @app.get('/api/v1/overview',response_model=Envelope[Overview],tags=['Overview'])
    def overview(f:dict=Depends(filters),s:AnalyticsService=Depends(service)):return s.overview(f)
    @app.get('/api/v1/market/history',response_model=Page[MarketRow],tags=['Market'])
    def history(f:dict=Depends(filters),p:tuple=Depends(page_params),s:AnalyticsService=Depends(service)):
        return s.envelope([dto(MarketRow,r) for r in filter_rows(s.market,f,True)],*p)
    @app.get('/api/v1/market/summary',response_model=Envelope[MarketSummary],tags=['Market'])
    def market_stats(f:dict=Depends(filters),s:AnalyticsService=Depends(service)):return s.envelope(market_summary(filter_rows(s.market,f,True)))
    @app.get('/api/v1/events',response_model=Page[Event],tags=['Events'])
    def events(f:dict=Depends(filters),p:tuple=Depends(page_params),s:AnalyticsService=Depends(service)):
        return s.envelope(events_from(filter_rows(s.reactions,f)),*p)
    @app.get('/api/v1/events/{source}/{event_id}',response_model=Envelope[EventDetail],tags=['Events'])
    def event(source:Literal['sec','nvidia'],event_id:str,s:AnalyticsService=Depends(service)):return s.event(source,event_id)
    @app.get('/api/v1/reactions',response_model=Page[Reaction],tags=['Reactions'])
    def reactions(f:dict=Depends(filters),p:tuple=Depends(page_params),s:AnalyticsService=Depends(service)):
        return s.envelope(filter_rows(s.reactions,f),*p)
    @app.get('/api/v1/reactions/summary',response_model=Envelope[ReactionSummary],tags=['Reactions'])
    def reaction_stats(f:dict=Depends(filters),s:AnalyticsService=Depends(service)):return s.envelope(reaction_summary(filter_rows(s.reactions,f)))
    @app.get('/api/v1/pipeline/status',response_model=Envelope[PipelineState],tags=['Pipeline'])
    def pipeline(s:AnalyticsService=Depends(operational)):return s.envelope(dto(PipelineState,s.state))
    @app.get('/api/v1/pipeline/executions',response_model=Page[Execution],tags=['Pipeline'])
    def executions(p:tuple=Depends(page_params),s:AnalyticsService=Depends(operational)):return s.executions(*p)
    @app.get('/api/v1/pipeline/metrics',response_model=Envelope[PipelineMetrics],tags=['Pipeline'])
    def metrics(s:AnalyticsService=Depends(operational)):return s.metrics()
    from analytics_api.scheduling import register_routes
    register_routes(app)
    return app

app=create_app()
