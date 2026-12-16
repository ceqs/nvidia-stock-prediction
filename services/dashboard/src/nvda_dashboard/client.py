"""Bounded HTTP transport. No database or production mock-data paths."""
import time
import httpx

class APIError(Exception):
    def __init__(self, code='API_UNAVAILABLE', message='The analytics API is unavailable. Please try Refresh shortly.'):
        self.code, self.message = code, message
        super().__init__(message)

class APIClient:
    def __init__(self, base_url, timeout=10.0, transport=None, sleep=time.sleep):
        self.base_url, self.timeout, self.transport, self.sleep = base_url.rstrip('/'), timeout, transport, sleep

    def get(self, path, params=None):
        query={k:v for k,v in (params or {}).items() if v is not None and v!=''}
        with httpx.Client(timeout=httpx.Timeout(self.timeout,connect=min(self.timeout,5)),transport=self.transport) as client:
            for attempt in range(3):
                try:
                    response=client.get(self.base_url+'/'+path.lstrip('/'),params=query)
                except httpx.RequestError:
                    if attempt==2:raise APIError() from None
                    self.sleep(0.25*2**attempt);continue
                if response.status_code in (429,502,503,504) and attempt<2:
                    try:delay=float(response.headers.get('Retry-After',0.25*2**attempt))
                    except ValueError:delay=3
                    if 0<=delay<=2:self.sleep(delay);continue
                if response.status_code==409:
                    raise APIError('GENERATION_CHANGED','A new Gold generation was published. Refreshing this view.')
                if response.status_code>=400:
                    code='NOT_FOUND' if response.status_code==404 else 'API_UNAVAILABLE'
                    raise APIError(code,'The selected record is unavailable.' if code=='NOT_FOUND' else 'Analytics could not be loaded. Check API readiness or try Refresh.')
                try:
                    payload=response.json()
                    if not isinstance(payload,dict) or 'data' not in payload or not isinstance(payload.get('meta'),dict):raise ValueError()
                    if query.get('generation_id') and payload['meta'].get('generation_id')!=query['generation_id']:
                        raise APIError('GENERATION_CHANGED','Generation changed during this view. Refresh to continue.')
                    return payload
                except (ValueError,TypeError,KeyError):raise APIError('INVALID_RESPONSE','The analytics API returned an invalid response.') from None
        raise APIError()
