from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Config:
    api_base_url: str = 'http://analytics-api:8000/api/v1'
    timeout: float = 10.0

    @classmethod
    def from_env(cls):
        return cls(os.getenv('ANALYTICS_API_BASE_URL', cls.api_base_url).rstrip('/'),
                   float(os.getenv('API_TIMEOUT_SECONDS', '10')))
