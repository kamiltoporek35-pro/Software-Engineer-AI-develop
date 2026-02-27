from sqlalchemy import select, update, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.database import JobExtraction, APIPatternRegistry, ValidJob
from app.models.schemas import ExtractionStatus, ExtractionMethod, JobDescriptionSchema
from app.core.logging import get_logger
from datetime import datetime, timedelta
from typing import Sequence

logger = get_logger(__name__)


class JobExtractionRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create(
        self,
        source_url: str,
        normalized_url: str,
        domain: str,
    ) -> JobExtraction:
        extraction = JobExtraction(
            source_url=source_url,
            normalized_url=normalized_url,
            domain=domain,
            status=ExtractionStatus.PENDING,
        )
        self._session.add(extraction)
        await self._session.flush()
        return extraction

    async def get_or_create(
        self,
        source_url: str,
        normalized_url: str,
        domain: str,
    ) -> tuple[JobExtraction, bool]:
        extraction = JobExtraction(
            source_url=source_url,
            normalized_url=normalized_url,
            domain=domain,
            status=ExtractionStatus.PENDING,
        )

        try:
            async with self._session.begin_nested():
                self._session.add(extraction)
                await self._session.flush()
            logger.debug("repository_get_or_create_created", extraction_id=extraction.id, normalized_url=normalized_url)
            return extraction, True
        except IntegrityError:
            result = await self._session.execute(
                select(JobExtraction).where(JobExtraction.normalized_url == normalized_url)
            )
            existing = result.scalar_one_or_none()
            if existing:
                logger.debug("repository_get_or_create_existing", extraction_id=existing.id, normalized_url=normalized_url)
                return existing, False
            raise

    async def reset_for_refresh(self, job_id: str, source_url: str, domain: str) -> None:
        values = {
            "source_url": source_url,
            "domain": domain,
            "status": ExtractionStatus.PENDING,
            "extraction_method": None,
            "title": None,
            "company": None,
            "location": None,
            "employment_type": None,
            "salary_range": None,
            "description": None,
            "responsibilities": [],
            "requirements": [],
            "benefits": [],
            "posted_date": None,
            "application_deadline": None,
            "remote_policy": None,
            "experience_level": None,
            "industry": None,
            "raw_metadata": {},
            "raw_html": None,
            "confidence_score": None,
            "error_message": None,
            "retry_count": 0,
            "completed_at": None,
            "updated_at": datetime.utcnow(),
        }

        await self._session.execute(
            update(JobExtraction).where(JobExtraction.id == job_id).values(**values)
        )
        logger.debug("repository_reset_for_refresh", job_id=job_id)

    async def get_by_id(self, job_id: str) -> JobExtraction | None:
        result = await self._session.execute(
            select(JobExtraction).where(JobExtraction.id == job_id)
        )
        return result.scalar_one_or_none()

    async def get_by_normalized_url(self, normalized_url: str) -> JobExtraction | None:
        result = await self._session.execute(
            select(JobExtraction).where(JobExtraction.normalized_url == normalized_url)
        )
        return result.scalar_one_or_none()

    async def find_recent_by_normalized_url(
        self,
        normalized_url: str,
        within_hours: int = 24,
    ) -> JobExtraction | None:
        cutoff = datetime.utcnow() - timedelta(hours=within_hours)
        result = await self._session.execute(
            select(JobExtraction).where(
                and_(
                    JobExtraction.normalized_url == normalized_url,
                    JobExtraction.created_at >= cutoff,
                    JobExtraction.status == ExtractionStatus.COMPLETED,
                )
            )
        )
        return result.scalar_one_or_none()

    async def update_status(
        self,
        job_id: str,
        status: ExtractionStatus,
        error_message: str | None = None,
    ) -> None:
        values = {"status": status, "updated_at": datetime.utcnow()}
        if error_message:
            values["error_message"] = error_message
        if status == ExtractionStatus.COMPLETED:
            values["completed_at"] = datetime.utcnow()

        await self._session.execute(
            update(JobExtraction).where(JobExtraction.id == job_id).values(**values)
        )
        logger.debug("repository_update_status", job_id=job_id, status=status.value)

    async def update_extraction_result(
        self,
        job_id: str,
        job_data: JobDescriptionSchema,
        method: ExtractionMethod,
        confidence_score: float,
        raw_html: str | None = None,
    ) -> None:
        values = {
            "status": ExtractionStatus.COMPLETED,
            "extraction_method": method,
            "title": job_data.title,
            "company": job_data.company,
            "location": job_data.location,
            "employment_type": job_data.employment_type,
            "salary_range": job_data.salary_range,
            "description": job_data.description,
            "responsibilities": job_data.responsibilities,
            "requirements": job_data.requirements,
            "benefits": job_data.benefits,
            "posted_date": job_data.posted_date,
            "application_deadline": job_data.application_deadline,
            "remote_policy": job_data.remote_policy,
            "experience_level": job_data.experience_level,
            "industry": job_data.industry,
            "raw_metadata": job_data.raw_metadata,
            "confidence_score": confidence_score,
            "completed_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
        if raw_html:
            values["raw_html"] = raw_html

        await self._session.execute(
            update(JobExtraction).where(JobExtraction.id == job_id).values(**values)
        )

    async def get_pending_jobs(self, limit: int = 100) -> Sequence[JobExtraction]:
        result = await self._session.execute(
            select(JobExtraction)
            .where(JobExtraction.status == ExtractionStatus.PENDING)
            .order_by(JobExtraction.created_at)
            .limit(limit)
        )
        return result.scalars().all()

    async def increment_retry(self, job_id: str) -> None:
        await self._session.execute(
            update(JobExtraction)
            .where(JobExtraction.id == job_id)
            .values(retry_count=JobExtraction.retry_count + 1)
        )


class ValidJobRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def mark_scraped_by_extraction_id(self, extraction_id: str) -> None:
        await self._session.execute(
            update(ValidJob)
            .where(ValidJob.extraction_id == extraction_id)
            .values(scraped_at=datetime.utcnow())
        )


class APIPatternRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_pattern_for_domain(self, domain: str) -> APIPatternRegistry | None:
        result = await self._session.execute(
            select(APIPatternRegistry)
            .where(
                and_(
                    APIPatternRegistry.domain_pattern == domain,
                    APIPatternRegistry.is_active == 1,
                )
            )
            .order_by(APIPatternRegistry.priority.desc())
        )
        return result.scalar_one_or_none()

    async def get_all_active_patterns(self) -> Sequence[APIPatternRegistry]:
        result = await self._session.execute(
            select(APIPatternRegistry)
            .where(APIPatternRegistry.is_active == 1)
            .order_by(APIPatternRegistry.priority.desc())
        )
        return result.scalars().all()

    async def update_success_rate(
        self,
        pattern_id: str,
        success: bool,
    ) -> None:
        pattern = await self._session.get(APIPatternRegistry, pattern_id)
        if pattern:
            if success:
                pattern.success_rate = min(1.0, pattern.success_rate + 0.01)
                pattern.last_success_at = datetime.utcnow()
            else:
                pattern.success_rate = max(0.0, pattern.success_rate - 0.05)
            await self._session.flush()
