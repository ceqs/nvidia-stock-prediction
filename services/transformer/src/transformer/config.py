from dataclasses import dataclass, field
from pathlib import Path
import os
from pymongo import MongoClient
from pymongo.write_concern import WriteConcern


@dataclass(frozen=True)
class Config:
    bronze_root: Path = Path('/data/bronze')
    state_root: Path = Path('/data/transformer-state')
    contract_root: Path = Path('/app/contracts/bronze')
    mongodb_host: str = 'mongodb'
    mongodb_port: int = 27017
    database: str = 'nvidia_analytics'
    username: str = ''
    password: str = field(default='', repr=False)

    @classmethod
    def from_env(cls):
        return cls(Path(os.getenv('BRONZE_ROOT', '/data/bronze')),
                   Path(os.getenv('TRANSFORMER_STATE_ROOT', '/data/transformer-state')),
                   Path(os.getenv('BRONZE_CONTRACT_ROOT', '/app/contracts/bronze')),
                   os.getenv('MONGODB_HOST', 'mongodb'), int(os.getenv('MONGODB_PORT', '27017')),
                   os.getenv('MONGODB_DATABASE', 'nvidia_analytics'),
                   os.getenv('MONGODB_TRANSFORMER_USERNAME', ''),
                   os.getenv('MONGODB_TRANSFORMER_PASSWORD', ''))


def connect(config):
    if not config.username or not config.password:
        raise ValueError('DATABASE_CONFIGURATION_MISSING')
    client = MongoClient(host=config.mongodb_host, port=config.mongodb_port,
                         username=config.username, password=config.password,
                         authSource=config.database, tz_aware=True,
                         serverSelectionTimeoutMS=5000, connectTimeoutMS=5000,
                         socketTimeoutMS=30000, retryWrites=False)
    client.admin.command('ping')
    return client.get_database(config.database, write_concern=WriteConcern(w=1, j=True))
