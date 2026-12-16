"""Collection-specific read interface. No write operation or arbitrary client query."""
from pymongo import MongoClient
from analytics_api.config import Settings

class MongoRepository:
    def __init__(self, settings: Settings):
        self.client = MongoClient(host=settings.host, port=settings.port, username=settings.username or None,
            password=settings.password or None, authSource=settings.database, tz_aware=True,
            serverSelectionTimeoutMS=settings.timeout_ms, connectTimeoutMS=settings.timeout_ms,
            socketTimeoutMS=settings.timeout_ms, maxPoolSize=20, minPoolSize=0, retryWrites=False)
        self.db = self.client[settings.database]

    def close(self): self.client.close()
    def ping(self): self.db.command('ping')
    def pipeline(self): return self.db.etl_batches.find_one({'_id': 'pipeline-state'})
    def market(self, generation):
        return list(self.db.gold_daily_summary.find({'generation_id': generation}, {'_id': 0}).sort('session', 1))
    def reactions(self, generation):
        return list(self.db.gold_market_reactions.find({'generation_id': generation}, {'_id': 0}))
    def build(self, generation):
        return self.db.etl_batches.find_one({'kind': 'execution', 'stage': 'gold', 'gold_generation_id': generation})
    def executions(self):
        return list(self.db.etl_batches.find({'kind': 'execution'}).sort([('started_at', -1), ('_id', 1)]))
    def processed(self, version):
        return list(self.db.etl_processed_files.find({'state': 'COMPLETED', 'transformation_version': version}))
