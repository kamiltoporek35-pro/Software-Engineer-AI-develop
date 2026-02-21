from arq import create_pool
from arq.connections import RedisSettings, ArqRedis
from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.extraction_service import ExtractionService

logger = get_logger(__name__)


async def extract_job(ctx: dict, job_id: str, url: str) -> dict:
    service = ExtractionService()
    return await service.process_job(job_id, url)


class WorkerSettings:
    functions = [extract_job]

    @staticmethod
    def redis_settings() -> RedisSettings:
        settings = get_settings()
        return RedisSettings.from_dsn(settings.redis_url)

    job_timeout = 300
    max_tries = 3
    queue_name = "job_extraction"


async def get_redis_pool() -> ArqRedis:
    settings = get_settings()
    return await create_pool(RedisSettings.from_dsn(settings.redis_url))
