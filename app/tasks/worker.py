from arq import create_pool
from arq.connections import RedisSettings, ArqRedis
from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.extraction_service import ExtractionService

logger = get_logger(__name__)


async def extract_job(ctx: dict, job_id: str, url: str) -> dict:
    logger.info("worker_extract_job_started", job_id=job_id, url=url)
    service = ExtractionService()
    result = await service.process_job(job_id, url)
    if result.get("status") == "completed":
        logger.info(
            "worker_extract_job_completed",
            job_id=job_id,
            method=result.get("method"),
        )
    elif result.get("status") == "failed":
        logger.error(
            "extract_job_failed",
            job_id=job_id,
            url=url,
            error=result.get("error", "Unknown error"),
        )
    return result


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
