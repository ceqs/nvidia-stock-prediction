"""Environment settings; credentials never appear in repr or connection URLs."""
from dataclasses import dataclass, field
import os

@dataclass(frozen=True)
class Settings:
    host: str = 'mongodb'
    port: int = 27017
    database: str = 'nvidia_analytics'
    username: str = field(default='', repr=False)
    password: str = field(default='', repr=False)
    timeout_ms: int = 3000

    @classmethod
    def from_env(cls):
        return cls(host=os.getenv('MONGODB_HOST', 'mongodb'), port=int(os.getenv('MONGODB_PORT', '27017')),
                   database=os.getenv('MONGODB_DATABASE', 'nvidia_analytics'), username=os.getenv('MONGODB_USERNAME', ''),
                   password=os.getenv('MONGODB_PASSWORD', ''), timeout_ms=int(os.getenv('MONGODB_TIMEOUT_MS', '3000')))
